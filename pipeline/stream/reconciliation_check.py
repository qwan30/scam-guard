"""Verify reconciliation event contracts at the live Kafka and PostgreSQL boundary."""

from .runtime import consume, publisher, reader, relay

TOPICS = (
    "reconciliation.exception.v1",
    "reconciliation.status.v1",
    "reconciliation_run.status.v1",
)
CONSUMERS = ("audit", "intelligence-worker")


def verify_delivery(dbs, configs):
    sender, viewer = dbs["sender"], dbs["viewer"]
    rows = sender.execute(
        """
        SELECT event_id::text, producer_source, tenant_id::text, event_type,
               aggregate_id::text, aggregate_version, payload
        FROM outbox WHERE event_type LIKE 'reconciliation%'
        """
    ).fetchall()
    assert {row[3] for row in rows} == set(TOPICS)
    pending = sender.execute(
        "SELECT count(*) FROM outbox WHERE event_type LIKE 'reconciliation%' AND published_at IS NULL"
    ).fetchone()[0]
    producer = publisher(configs["sender"])
    sent = 0
    while batch := relay(sender, producer):
        sent += batch
        assert sent <= len(rows)
    assert sent == pending
    assert sender.execute(
        "SELECT count(*) FROM outbox WHERE event_type LIKE 'reconciliation%' AND published_at IS NULL"
    ).fetchone() == (0,)
    for name in CONSUMERS:
        consumer = reader(configs["viewer"], TOPICS, name=name)
        try:
            for _ in rows:
                assert consume(viewer, consumer, name=name)
        finally:
            consumer.close()
        received = viewer.execute(
            """
            SELECT event_id, source, tenant, topic, aggregate_id, seq, body->'payload'
            FROM stream.inbox WHERE scope='live' AND consumer_name=%s
            """,
            (name,),
        ).fetchall()
        assert sorted(received) == sorted(rows)
        assert viewer.execute(
            "SELECT count(*) FROM stream.dlq WHERE scope='live' AND consumer_name=%s",
            (name,),
        ).fetchone() == (0,)
    print(
        "PASS reconciliation outbox to Kafka and both consumer inboxes",
        len(rows),
        CONSUMERS,
    )


def deliver_payment(dbs, configs):
    sender, viewer = dbs["sender"], dbs["viewer"]
    producer = publisher(configs["sender"])
    while relay(sender, producer):
        pass
    consumer = reader(
        configs["viewer"], ["payments.posted.v1", "account.ledger.changed.v1"]
    )
    try:
        for _ in range(3):
            assert consume(viewer, consumer)
    finally:
        consumer.close()
    assert viewer.execute("SELECT count(*) FROM stream.dlq").fetchone() == (0,)
