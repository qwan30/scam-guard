"""Exercise support events through live Kafka and isolated replay."""

import argparse
import json
from contextlib import ExitStack
from collections import Counter

from .core_check import REPLAY, T, kafka, provision, sandbox
from .runtime import consume, publisher, reader, relay
from run_appeals import run


SNAPSHOT_TABLES = (
    "ledger_postings",
    "ledger_entries",
    "transfer_intents",
    "recipient_verifications",
    "consents",
    "scam_checks",
    "risk_tags",
    "authority_epochs",
    "reports",
    "case_reports",
    "evidence_requests",
    "appeals",
    "incidents",
    "customer_notifications",
    "notification_deliveries",
)


def snapshot(w):
    fields = ", ".join(
        f"""'{table}', (select encode(sha256(convert_to(
            coalesce(jsonb_agg(to_jsonb(r) order by to_jsonb(r)), '[]')::text, 'UTF8'
        )), 'hex') from {table} r where tenant_id='{T}')"""
        for table in SNAPSHOT_TABLES
    )
    result = json.loads(w.sql(f"select jsonb_build_object({fields})"))
    assert set(result) == set(SNAPSHOT_TABLES)
    return result


def verify(
    stack, w, requests=False, reports=False, tags=False, checks=False, payees=False
):
    if payees:
        from tests.payee.run_payee import run as verify_payees

        verify_payees(w)
    elif checks:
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
    if payees:
        ids = set(
            w.sql(
                f"select id from recipient_verifications where tenant_id='{T}'"
            ).splitlines()
        )
        records = [
            body
            for _, body in events
            if body["event_type"] == "recipient_verification.status.v1"
        ]
        assert len(ids) == len(records) == 7
        assert ids == {body["aggregate_id"] for body in records}
        for body in records:
            assert body["aggregate_version"] == 1
            assert body["payload"] == dict(
                resource_ref=body["aggregate_id"], status="RECORDED"
            )
    elif checks:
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
            for attempt in range(1 if scope == "live" else 2):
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
                current = snapshot(w)
                changed = [name for name in original if original[name] != current[name]]
                assert not changed, (scope, attempt, changed)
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
    mode.add_argument("--payees", action="store_true")
    args = parser.parse_args()
    with ExitStack() as stack:
        verify(
            stack,
            stack.enter_context(
                sandbox(
                    tls=args.requests
                    or args.reports
                    or args.tags
                    or args.checks
                    or args.payees
                )
            ),
            args.requests,
            args.reports,
            args.tags,
            args.checks,
            args.payees,
        )
