"""Exercise support events through live Kafka and isolated replay."""

import argparse
from contextlib import ExitStack
from collections import Counter

from .core_check import REPLAY, T, kafka, provision, sandbox
from .runtime import consume, publisher, reader, relay
from run_appeals import run, payments


def snapshot(w):
    return (
        payments(w),
        w.sql(
            f"select to_jsonb(j) from scam_checks j where tenant_id='{T}' order by id"
        ),
        w.sql(
            f"select id,status,version,revoked_at from risk_tags where tenant_id='{T}' order by id"
        ),
        w.sql(
            f"select resource_type,resource_id,epoch from authority_epochs where tenant_id='{T}' and resource_type in ('REPORT','TAG_SET') order by 1,2"
        ),
        w.sql(
            f"select id,status,version from reports where tenant_id='{T}' order by id"
        ),
        w.sql(
            f"select case_id,report_id,revision,valid_to from case_reports where tenant_id='{T}' order by id"
        ),
        w.sql(
            f"select id,state,version from evidence_requests where tenant_id='{T}' order by id"
        ),
        w.sql(
            f"""select id, state, version from appeals where tenant_id='{T}' order by id"""
        ),
        w.sql(
            f"""select id, state, version from incidents where tenant_id='{T}' order by id"""
        ),
        w.sql(f"""select id, version, delivery_status, attempt, acknowledged_at
            from customer_notifications where tenant_id='{T}' order by id"""),
        w.sql(f"""select notification_id, delivered_at from notification_deliveries
            where tenant_id='{T}' order by notification_id"""),
    )


def verify(stack, w, requests=False, reports=False, tags=False, checks=False):
    if checks:
        from run_checks import verify as exercise

        exercise(w)
    elif tags:
        from run_tags import exercise

        exercise(w)
    elif reports:
        from run_reports import exercise

        exercise(w)
    elif requests:
        from run_evidence_requests import exercise

        exercise(w)
    else:
        run(w)
    original = snapshot(w)
    dbs = provision(stack, w)
    dbs["sender"].execute("SET TIME ZONE 'UTC'")
    events = (
        dbs["sender"]
        .execute("""
        select event_id::text, to_jsonb(o)-array['partition_key','aggregate_type','published_at','created_at']
        from outbox o order by event_id
    """)
        .fetchall()
    )
    for _, body in events:
        assert body["tenant_id"] == T
        for field in ("occurred_at", "available_at"):
            body[field] = body[field].replace("+00:00", "Z")
    topics = sorted({body["event_type"] for _, body in events})
    if checks:
        lifecycles = {}
        for _, event in events:
            if event["event_type"] != "scamchecks.status.v1":
                continue
            payload = event["payload"]
            assert set(payload) == {"resource_ref", "status"}
            assert payload["resource_ref"] == event["aggregate_id"]
            lifecycles.setdefault(event["aggregate_id"], []).append(
                (event["aggregate_version"], payload["status"])
            )
        expected = Counter(
            {
                ("QUEUED", "PROCESSING", "READY", "EXPIRED"): 3,
                ("QUEUED", "PROCESSING", "FAILED"): 1,
                ("QUEUED", "PROCESSING", "CANCELLED"): 1,
                ("QUEUED", "EXPIRED"): 1,
            }
        )
        assert (
            Counter(
                tuple(state for _, state in sorted(rows))
                for rows in lifecycles.values()
            )
            == expected
        )
        for rows in lifecycles.values():
            assert sorted(v for v, _ in rows) == list(range(1, len(rows) + 1))
    elif tags:
        assert Counter(
            body["payload"]["status"]
            for _, body in events
            if body["event_type"] == "reports.status.v1"
        ) == Counter(RECEIVED=4, TRIAGED=4, VERIFIED=4, REVOKED=1)
        assert Counter(
            body["payload"]["status"]
            for _, body in events
            if body["event_type"] == "risk.tag.changed.v1"
        ) == Counter(CANDIDATE=4, VERIFIED=4, REVOKED=2, EXPIRED=1)
    elif reports:
        assert Counter(
            body["payload"]["status"]
            for _, body in events
            if body["event_type"] == "reports.status.v1"
        ) == Counter(
            RECEIVED=5, TRIAGED=3, VERIFIED=1, REJECTED=1, INCONCLUSIVE=1, REVOKED=2
        )
        assert {"cases.status.v1", "notifications.requested.v1"} <= set(topics)
        assert [
            body["payload"]["status"]
            for _, body in events
            if body["event_type"] == "risk.tag.changed.v1"
        ] == ["REVOKED"]
    elif requests:
        assert Counter(
            body["payload"]["status"]
            for _, body in events
            if body["event_type"] == "evidence.requests.status.v1"
        ) == Counter(OPEN=4, DECLINED=1, FULFILLED=1, EXPIRED=1, CANCELLED=1)
        assert "notifications.requested.v1" in topics
    else:
        assert {
            "appeals.status.v1",
            "incidents.status.v1",
            "notifications.requested.v1",
            "notifications.status.v1",
        } <= set(topics)
        assert (
            sum(body["event_type"] == "appeals.status.v1" for _, body in events) == 20
        )
    configs = kafka(stack, topics)
    for scope, writer, viewer in (
        ("live", "sender", "viewer"),
        (REPLAY, "replayer", "replayer"),
    ):
        producer = publisher(configs[writer])
        consumer = reader(configs[viewer], topics, scope)
        db = dbs[viewer]
        try:
            for _ in range(1 if scope == "live" else 2):
                assert relay(dbs[writer], producer, scope, limit=len(events)) == len(
                    events
                )
                for _ in events:
                    assert consume(db, consumer, scope)
                rows = db.execute(
                    """
                    select event_id,body from stream.inbox
                    where scope=%s and consumer_name='projection' order by event_id
                """,
                    (scope,),
                ).fetchall()
                assert rows == events
                assert db.execute("select count(*) from stream.dlq").fetchone() == (0,)
                assert snapshot(w) == original
        finally:
            consumer.close()
    print(
        "PASS support Kafka full envelope parity, duplicate replay, unchanged receipts, outcomes and payments",
        len(events),
        topics,
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--requests", action="store_true")
    mode.add_argument("--reports", action="store_true")
    mode.add_argument("--tags", action="store_true")
    mode.add_argument("--checks", action="store_true")
    args = parser.parse_args()
    with ExitStack() as stack:
        verify(
            stack,
            stack.enter_context(
                sandbox(tls=args.requests or args.reports or args.tags or args.checks)
            ),
            args.requests,
            args.reports,
            args.tags,
            args.checks,
        )
