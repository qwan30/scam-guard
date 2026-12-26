"""Incident HTTP receipts, staff lifecycle and immutable payment regression."""

import secrets
import sys
from pathlib import Path

import psycopg

from run import check, check_journal, create, problem, send, simultaneous
from sandbox import T, U, sandbox, uid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cases"))
from run_cases import analyst  # noqa: E402

OTHER = T[:-1] + "2"
PATH = "/incidents"


def payments(w):
    return w.sql(f"""SELECT p.id, p.transfer_id, p.posting_type, i.amount_minor,
                          i.state, i.state_version, to_jsonb(e)
        FROM ledger_postings p LEFT JOIN transfer_intents i
          ON (i.tenant_id,i.id)=(p.tenant_id,p.transfer_id)
        LEFT JOIN ledger_entries e ON (e.tenant_id,e.posting_id)=(p.tenant_id,p.id)
        WHERE p.tenant_id='{T}' ORDER BY p.id,e.id""")


def intake(w, body, unposted):
    key = uid()

    def submit():
        return w.call(PATH, body, key=key)

    problem(w.call(PATH, body, method="POST"), 400, "IDEMPOTENCY_KEY_REQUIRED")
    ids = body["transfer_ids"]
    for invalid in ([], ids[:1] * 2, [uid() for _ in range(101)]):
        problem(
            w.call(PATH, body | {"transfer_ids": invalid}, key=uid()),
            400,
            "MALFORMED_REQUEST",
        )
    for bad, status, error in [
        (unposted, 409, "STATE_CONFLICT"),
        (uid(), 404, "RESOURCE_NOT_FOUND"),
    ]:
        problem(
            w.call(PATH, body | {"transfer_ids": [ids[0], bad]}, key=uid()),
            status,
            error,
        )
    assert w.sql("select count(*) from incidents") == "0"
    assert w.sql("select count(*) from incident_intents") == "0"
    replies = simultaneous(8, lambda _: submit())
    receipt = check(submit(), 201)
    assert receipt == {"status": "RECEIVED", "version": 1, "id": receipt["id"]}
    assert sum(r.headers.get("Idempotency-Replayed") == "false" for r in replies) == 1
    for r in replies:
        assert check(r, 201) == receipt and r.headers["ETag"] == '"1"'
    problem(
        w.call(PATH, body | {"reason_code": "OTHER"}, key=key),
        409,
        "IDEMPOTENCY_CONFLICT",
    )
    route = PATH + "/" + receipt["id"]
    assert check(w.call(route), 200) == receipt
    for token in (w.token(tenant=OTHER), w.token(user=U[:-1] + "2")):
        problem(w.call(PATH, body, key=uid(), token=token), 404, "RESOURCE_NOT_FOUND")
        for suffix in ("", "/timeline"):
            problem(w.call(route + suffix, token=token), 404, "RESOURCE_NOT_FOUND")
    assert w.sql("select count(*) from incidents") == "1"
    assert sorted(
        w.sql(
            f"select intent_id from incident_intents where incident_id='{receipt['id']}' and valid_to is null"
        ).splitlines()
    ) == sorted(ids)
    print(
        "PASS incident multi-payment atomic receipt, concurrent retry, malformed requests and owner/tenant isolation"
    )
    return receipt, submit


def lifecycle(w, incident, posting):
    actor, _ = analyst(w)
    other, _ = analyst(w)

    def act(action, version, who=actor, evidence=None, assessment=None):
        proof = f"'{evidence}'" if evidence else "NULL"
        verdict = f"'{assessment}'" if assessment else "NULL"
        return w.sql(f"""begin;
            set local role sentinel_wallet;
            set local app.tenant_id='{T}';
            set local app.user_id='{who}';
            select incident_act('{who}',now()+interval '1 hour','{incident}',{version},
            '{action}',{proof},{verdict},'{secrets.token_hex(16)}');
            commit;""")

    seller = U[:-1] + "2"
    w.sql(f"""insert into role_grants(tenant_id,id,user_id,role,scope,granted_at)
        values('{T}',gen_random_uuid(),'{seller}','ANALYST','CASE_QUEUE',now());
        update accounts set owner_id='{other}' where tenant_id='{T}' and owner_id='{seller}'""")
    assert act("triage", 1, who=seller) == "RESOURCE_NOT_FOUND"
    assert act("triage", 1, who=other) == "RESOURCE_NOT_FOUND"
    w.sql(
        f"update accounts set owner_id='{seller}' where tenant_id='{T}' and owner_id='{other}'"
    )
    print(
        "PASS original recipient and successor excluded from incident triage after rotation"
    )
    assert act("investigate", 1) == "STATE_CONFLICT"
    assert act("triage", 1) == "OK"
    assert act("investigate", 2, who=other) == "RESOURCE_NOT_FOUND"
    assert act("investigate", 1) == "VERSION_CONFLICT"
    assert act("investigate", 2) == "OK"
    assert act("request_action", 3) == "OK"
    assert act("investigate", 4) == "OK"
    assert (
        act("record_outcome", 5, evidence=uid(), assessment="INCONCLUSIVE")
        == "STATE_CONFLICT"
    )
    assert (
        act("record_outcome", 5, evidence=posting, assessment="CONFIRMED")
        == "STATE_CONFLICT"
    )
    assert act("record_outcome", 5, evidence=posting, assessment="INCONCLUSIVE") == "OK"
    assert act("record_outcome", 5, evidence=posting, assessment="INCONCLUSIVE") == "OK"
    assert (
        act("record_outcome", 5, evidence=uid(), assessment="INCONCLUSIVE")
        == "STATE_CONFLICT"
    )
    password = secrets.token_hex(32)
    login = f"sg_incident_{T}"
    w.sql(
        f"""CREATE ROLE "{login}" LOGIN PASSWORD '{password}' IN ROLE sentinel_incident"""
    )
    with psycopg.connect(
        host="127.0.0.1",
        port=w.pg.ports["5432/tcp"][0]["HostPort"],
        dbname="postgres",
        user=login,
        password=password,
        connect_timeout=5,
        autocommit=True,
    ) as db:

        def service(action, version, tenant=T):
            with db.transaction():
                db.execute("select set_config('app.tenant_id', %s,true)", (tenant,))
                return db.execute(
                    "select incident_service(%s,%s::bigint,%s,%s)",
                    (incident, version, action, secrets.token_hex(16)),
                ).fetchone()[0]

        assert service("close", 6, OTHER) == "FORBIDDEN"
        assert service("close", 6) == "OK"
        assert service("reopen", 7) == "OK"
        assert service("close", 6) == "OK"
        assert service("reopen", 7) == "OK"
    print(
        "PASS assigned investigation, stale version, unsupported fraud finding rejected, inconclusive outcome and scoped service close/reopen"
    )


def history(w, receipt, submit):
    statuses = [
        "RECEIVED",
        "TRIAGED",
        "INVESTIGATING",
        "ACTION_REQUIRED",
        "INVESTIGATING",
        "OUTCOME_READY",
        "CLOSED",
        "INVESTIGATING",
    ]
    incident = receipt["id"]
    route = PATH + "/" + incident
    timeline = route + "/timeline"
    replay = submit()
    assert (
        check(replay, 201) == receipt
        and replay.headers["Idempotency-Replayed"] == "true"
    )
    latest = w.call(route)
    assert check(latest, 200) == dict(id=incident, version=8, status=statuses[-1])
    assert latest.headers["ETag"] == '"8"'
    first = check(w.call(timeline + "?limit=3"), 200)
    assert first["has_more"] and len(first["items"]) == 3
    rest = check(w.call(timeline + "?cursor=" + first["next_cursor"]), 200)
    assert not rest["has_more"] and rest["next_cursor"] is None
    events = first["items"] + rest["items"]
    assert check(w.call(timeline), 200)["items"] == events
    assert [r["status"] for r in events] == statuses[::-1]
    problem(w.call(timeline + "?limit=101"), 400, "MALFORMED_REQUEST")
    problem(w.call(timeline + "?cursor=x"), 400, "MALFORMED_REQUEST")
    problem(
        w.call("/me/notifications?cursor=" + first["next_cursor"]),
        400,
        "MALFORMED_REQUEST",
    )
    assert w.sql(
        f"select template from customer_notifications where resource_ref='{incident}' order by revision"
    ).splitlines() == ["INCIDENT_" + status for status in statuses]
    assert w.sql(
        f"select aggregate_version from outbox where aggregate_id='{incident}' and event_type='incidents.status.v1' order by aggregate_version"
    ).splitlines() == [str(i) for i in range(1, 9)]
    w.sql(
        f"update role_grants set revoked_at=now() where tenant_id='{T}' and user_id='{U}'"
    )
    for response in (submit(), w.call(route), w.call(timeline)):
        problem(response, 403, "FORBIDDEN")
    print(
        "PASS original receipt replay, scoped timeline pagination, all revision notifications and revoked access"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with sandbox() as wallet:
        transfers = [check(send(wallet, create(wallet)), 200) for _ in range(2)]
        pending = create(wallet).json()["transfer_id"]
        before = payments(wallet)
        payload = dict(
            transfer_ids=[t["transfer_id"] for t in transfers],
            reason_code="SUSPECTED_SCAM",
        )
        record, retry = intake(wallet, payload, pending)
        lifecycle(wallet, record["id"], transfers[0]["receipt_id"])
        history(wallet, record, retry)
        assert payments(wallet) == before
        check_journal(wallet)
