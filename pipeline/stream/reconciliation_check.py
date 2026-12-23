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
        FROM outbox WHERE published_at IS NULL
        """
    ).fetchall()
    assert {row[3] for row in rows} == set(TOPICS)
    producer = publisher(configs["sender"])
    sent = 0
    while batch := relay(sender, producer):
        sent += batch
        assert sent <= len(rows)
    assert sent == len(rows)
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
        "PASS reconciliation outbox to Kafka and both consumer inboxes", sent, CONSUMERS
    )
