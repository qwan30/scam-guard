"""G16 evidence requests against TLS Core, live object storage and PostgreSQL."""

import os
import secrets
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

from psycopg.conninfo import make_conninfo
from run import check, check_journal, create, problem, simultaneous
from run_incidents import analyst, payments
from sandbox import T, U, sandbox, uid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evidence"))
from run_binding import Worker, evidence, grant, login  # noqa: E402


def deadline(seconds):
    return (
        (datetime.now(UTC) + timedelta(seconds=seconds))
        .isoformat()
        .replace("+00:00", "Z")
    )


def race(work, status, state, version):
    key = uid()
    replies = simultaneous(4, lambda _: work(key))
    assert (
        sum(r.headers.get("Idempotency-Replayed") == "false" for r in replies) == 1
    ), [(r.status_code, r.text[:300]) for r in replies]
    receipt = check(replies[0], status)
    assert receipt == dict(id=str(UUID(receipt["id"])), status=state, version=version)
    for reply in replies:
        assert (
            check(reply, status) == receipt and reply.headers["ETag"] == f'"{version}"'
        )
    return receipt["id"], key


def lifecycle(w, actor, other, open_request):
    rid = open_request()

    def cancel(user):
        return w.sql(f"""begin;
            set local role sentinel_wallet;
            set local app.tenant_id='{T}';
            set local app.user_id='{user}';
            select result from evidence_request_act('{user}',now()+interval '1 hour',
                 '{rid}','cancel',1,'{{}}','{secrets.token_hex(16)}');
            commit;""")

    assert cancel(other) == "RESOURCE_NOT_FOUND"
    assert cancel(actor) == "OK"
    assert (
        w.sql(f"select state,version from evidence_requests where id='{rid}'")
        == "CANCELLED|2"
    )
    name = f"sg_request_{T}"
    password = secrets.token_hex(32)
    w.sql(
        f'''CREATE ROLE "{name}" LOGIN PASSWORD '{password}' IN ROLE sentinel_request'''
    )
    dsn = make_conninfo(w.env["WALLET_DATABASE_URL"][5:], user=name, password=password)

    def expire(count):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pipeline.notifications",
                "--expire-requests",
                "--tenant",
                T,
                "--batch",
                "10",
            ],
            env={**os.environ, "REQUEST_DSN": dsn},
            capture_output=True,
            text=True,
            timeout=20,
            check=True,
        )
        assert result.stdout.strip() == f"processed={count}", result.stdout

    rid = open_request(seconds=4)
    expire(0)
    time.sleep(4.1)
    problem(
        w.call(f"/evidence-requests/{rid}/decline", key=uid(), tag='"1"'),
        410,
        "RESOURCE_EXPIRED",
    )
    expire(1)
    expire(0)
    assert (
        w.sql(f"select state,version from evidence_requests where id='{rid}'")
        == "EXPIRED|2"
    )


def refs(w, actor, rid):
    return w.sql(f"""begin;
        set local role sentinel_wallet;
        set local app.tenant_id='{T}';
        set local app.user_id='{actor}';
        select * from evidence_request_refs('{actor}',now()+interval '1 hour','{rid}');
        commit;""")


def run(w, worker):
    actor, token = analyst(w)
    other, peer = analyst(w)
    held = check(create(w, 4), 201)
    assert held["state"] == "HELD"
    intent = UUID(held["transfer_id"])
    cid = w.sql(
        f"select case_id from review_requests where tenant_id='{T}' and intent_id='{intent}'"
    )
    path = f"/cases/{cid}"
    assigned = check(
        w.call(
            path + "/assign", dict(assignee_id=actor), token=token, key=uid(), tag='"1"'
        ),
        200,
    )
    assert assigned["version"] == 2

    def snapshot():
        return payments(w), w.sql(f"""select to_jsonb(i),to_jsonb(r)
           from transfer_intents i join review_requests r on (i.tenant_id,i.id)=(r.tenant_id,r.intent_id)
           where i.tenant_id='{T}' and i.id='{intent}'""")

    before = snapshot()
    body = dict(owner_ref=U, purpose="EVIDENCE_CHECK", deadline=deadline(300))

    def request(key, data=body, auth=token, tag='"2"'):
        return w.call(path + "/evidence-requests", data, key=key, token=auth, tag=tag)

    def open_request(seconds=300):
        return str(
            UUID(
                check(request(uid(), dict(body, deadline=deadline(seconds))), 201)["id"]
            )
        )

    problem(request(uid(), auth=peer), 404, "RESOURCE_NOT_FOUND")
    problem(
        request(uid(), dict(body, owner_ref=U[:-1] + "2")), 404, "RESOURCE_NOT_FOUND"
    )
    problem(request(uid(), tag='"1"'), 412, "VERSION_CONFLICT")
    problem(
        request(uid(), dict(body, deadline=deadline(864000))), 409, "STATE_CONFLICT"
    )
    problem(
        request(uid(), dict(body, deadline="2032-02-31T09:00:00Z")),
        400,
        "MALFORMED_REQUEST",
    )
    rid, _ = race(request, 201, "OPEN", 1)
    problem(request(uid()), 409, "STATE_CONFLICT")
    notices = check(w.call("/me/notifications"), 200)["items"]
    opened = [n["id"] for n in notices if n["template_key"] == "EVIDENCE_REQUEST_OPEN"]
    assert opened == [rid]
    rid = opened[0]
    peer_items = check(
        w.call("/me/notifications", token=w.token(user=U[:-1] + "2")), 200
    )["items"]
    assert not any(n["id"] == rid for n in peer_items)
    consent = grant(w)
    eid = evidence(w, worker, consent)["evidence_id"]
    response = dict(consent_id=consent, evidence_ids=[eid])

    def fulfill(key, data=response, auth=None, tag='"1"'):
        return w.call(
            f"/evidence-requests/{rid}/responses", data, key=key, token=auth, tag=tag
        )

    for outsider in (w.token(user=U[:-1] + "2"), w.token(tenant=T[:-1] + "2")):
        problem(fulfill(uid(), auth=outsider), 404, "RESOURCE_NOT_FOUND")
    problem(
        fulfill(uid(), dict(response, evidence_ids=[eid, eid])),
        400,
        "MALFORMED_REQUEST",
    )
    problem(fulfill(uid(), tag='"99"'), 412, "VERSION_CONFLICT")
    problem(
        fulfill(uid(), dict(response, consent_id=grant(w, "PAYEE_CHECK"))),
        403,
        "FORBIDDEN",
    )
    fulfilled, key = race(fulfill, 200, "FULFILLED", 2)
    assert fulfilled == rid
    another = evidence(w, worker, consent)["evidence_id"]
    problem(
        fulfill(key, dict(response, evidence_ids=[another])),
        409,
        "IDEMPOTENCY_CONFLICT",
    )
    assert refs(w, actor, rid) == f"{eid}|1"
    assert refs(w, other, rid) == ""
    check(w.call(f"/consents/{consent}/withdraw", key=uid(), tag='"1"'), 200)
    assert refs(w, actor, rid) == ""
    problem(fulfill(key), 403, "FORBIDDEN")

    declined = open_request(seconds=10)

    def decline(key, auth=None):
        return w.call(
            f"/evidence-requests/{declined}/decline", token=auth, key=key, tag='"1"'
        )

    problem(decline(uid(), w.token(user=U[:-1] + "2")), 404, "RESOURCE_NOT_FOUND")
    receipt, decline_key = race(decline, 200, "DECLINED", 2)
    assert receipt == declined
    lifecycle(w, actor, other, open_request)
    time.sleep(6.1)
    replay = decline(decline_key)
    assert check(replay, 200)["id"] == declined
    assert replay.headers["Idempotency-Replayed"] == "true"
    from collections import Counter

    notices = check(w.call("/me/notifications?limit=50"), 200)["items"]
    assert Counter(
        n["template_key"].removeprefix("EVIDENCE_REQUEST_")
        for n in notices
        if n["template_key"].startswith("EVIDENCE_REQUEST_")
    ) == Counter(OPEN=4, DECLINED=1, FULFILLED=1, CANCELLED=1, EXPIRED=1)
    assert snapshot() == before
    check_journal(w)
    print(
        "PASS G16 assigned request, upload, owner response, replay fencing, decline, cancellation, expiry and unchanged hold/ledger"
    )


def exercise(wallet):
    with login(wallet, "evidence") as conn:
        run(
            wallet,
            Worker(
                conn,
                T,
                Path(wallet.env["WALLET_OBJECT_ROOT"]),
                secrets.token_bytes(32),
                None,
            ),
        )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with sandbox(tls=True) as wallet:
        exercise(wallet)
