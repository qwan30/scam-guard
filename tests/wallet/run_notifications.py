"""Exercise the consumer inbox, G20 transitions and tenant-bound delivery worker."""

import os
import secrets
import subprocess
import sys

from run import check, check_journal, create, problem, send, simultaneous
from sandbox import T, U, sandbox, uid

INBOX = "/me/notifications"
OTHER = T[:-1] + "2"


def items(w):
    return check(w.call(INBOX), 200)["items"]


def populate(w):
    assert not items(w)
    held = create(w, 4)
    assert held.json()["state"] == "HELD"
    assert check(send(w, held, "cancel"), 200)["state"] == "CANCELLED"
    assert create(w, 5).json()["state"] == "DENIED"
    ready = create(w)
    key = uid()
    receipt = check(send(w, ready, key=key), 200)
    assert receipt["state"] == "POSTED"
    assert check(send(w, ready, key=key), 200) == receipt
    rows = items(w)
    assert len(rows) == 5, rows
    assert {r["template_key"] for r in rows} == {
        "TRANSFER_HELD",
        "TRANSFER_CANCELLED",
        "TRANSFER_DENIED",
        "TRANSFER_READY",
        "TRANSFER_POSTED",
    }
    assert all(
        r["version"] == 1 and r["status"] == "PENDING" and "acknowledged_at" not in r
        for r in rows
    )
    first = check(w.call(INBOX + "?limit=2"), 200)
    cursor = first["next_cursor"]
    assert first["has_more"] and cursor
    more = check(w.call(INBOX + "?cursor=" + cursor), 200)
    assert not more["has_more"] and more["next_cursor"] is None
    assert first["items"] + more["items"] == rows
    for suffix in ("?limit=0", "?limit=101", "?limit=2&limit=3", "?cursor=x"):
        problem(w.call(INBOX + suffix), 400, "MALFORMED_REQUEST")
    for token in (w.token(user=U[:-1] + "2"), w.token(tenant=OTHER)):
        assert not check(w.call(INBOX, token=token), 200)["items"]
        problem(
            w.call(INBOX + "?cursor=" + cursor, token=token), 400, "MALFORMED_REQUEST"
        )
        problem(
            w.call(f"{INBOX}/{rows[0]['id']}/ack", key=uid(), tag='"1"', token=token),
            404,
            "RESOURCE_NOT_FOUND",
        )
    print(
        "PASS transfer notifications, confirmation replay, scoped cursors and owner isolation"
    )
    return {r["template_key"]: r["id"] for r in rows}


def acknowledge(w, nid):
    path = f"{INBOX}/{nid}/ack"
    key = uid()

    def submit():
        return w.call(path, key=key, tag='"1"')

    problem(w.call(path, key=uid()), 428, "PRECONDITION_REQUIRED")
    problem(w.call(path, method="POST", tag='"1"'), 400, "IDEMPOTENCY_KEY_REQUIRED")
    problem(w.call(path, {}, key=uid(), tag='"1"'), 400, "MALFORMED_REQUEST")
    replies = simultaneous(8, lambda _: submit())
    ack = check(replies[0], 200)
    assert ack["version"] == 2 and ack["acknowledged_at"] and ack["status"] == "PENDING"
    assert all(check(r, 200) == ack and r.headers["ETag"] == '"2"' for r in replies)
    assert sum(r.headers["Idempotency-Replayed"] == "false" for r in replies) == 1
    problem(w.call(path, key=key, tag='"2"'), 409, "IDEMPOTENCY_CONFLICT")
    problem(w.call(path, key=uid(), tag='"1"'), 412, "VERSION_CONFLICT")
    problem(w.call(path, key=uid(), tag='"2"'), 409, "STATE_CONFLICT")
    w.sql(
        f"update role_grants set revoked_at=now() where tenant_id='{T}' and user_id='{U}'"
    )
    problem(submit(), 403, "FORBIDDEN")
    problem(w.call(INBOX), 403, "FORBIDDEN")
    w.sql(
        f"update role_grants set revoked_at=null where tenant_id='{T}' and user_id='{U}'"
    )
    print(
        "PASS concurrent acknowledgment, independent delivery state, version, replay and revoked access"
    )
    return ack, submit


def dispatcher(w):
    password = secrets.token_urlsafe(32)
    w.sql(
        f"""CREATE ROLE "sg_notify_{T}" LOGIN PASSWORD '{password}' IN ROLE sentinel_notification"""
    )
    port = w.pg.ports["5432/tcp"][0]["HostPort"]
    dsn = f"postgresql://sg_notify_{T}:{password}@127.0.0.1:{port}/postgres"

    def dispatch(tenant=T, batch=100, ok=True):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pipeline.notifications",
                "--tenant",
                tenant,
                "--batch",
                str(batch),
            ],
            capture_output=True,
            timeout=30,
            env=os.environ | {"NOTIFICATION_DSN": dsn},
        )
        assert password.encode() not in result.stdout + result.stderr
        assert (result.returncode == 0) == ok, result.stderr[:350]

    return dispatch


def deliver(w, ids, ack, submit):
    dispatch = dispatcher(w)
    dispatch(tenant=OTHER, ok=False)
    dispatch(batch=0, ok=False)
    assert all(r["status"] == "PENDING" for r in items(w))
    capped = ids["TRANSFER_CANCELLED"]
    recovered = ids["TRANSFER_POSTED"]
    w.sql(f"""CREATE FUNCTION reject_delivery() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF NEW.notification_id IN ('{capped}','{recovered}') THEN
            RAISE EXCEPTION 'DELIVERY_UNAVAILABLE' USING ERRCODE='P0001';
          END IF;
          RETURN NEW;
        END $$;
        CREATE TRIGGER delivery_outage BEFORE INSERT ON notification_deliveries
        FOR EACH ROW EXECUTE FUNCTION reject_delivery()""")
    dispatch()
    failed = {r["id"]: r for r in items(w) if r["status"] == "FAILED"}
    assert set(failed) == {capped, recovered}
    assert failed[recovered]["acknowledged_at"] == ack["acknowledged_at"]

    def read(nid):
        return next(r for r in items(w) if r["id"] == nid)

    def mark(nid):
        before = read(nid)
        reply = w.call(f"{INBOX}/{nid}/ack", key=uid(), tag=f'"{before["version"]}"')
        after = check(reply, 200)
        assert after["status"] == before["status"] and after["acknowledged_at"]
        return after

    w.sql(
        f"update customer_notifications set next_attempt_at=now()+interval '1 hour' where id='{recovered}'"
    )
    assert mark(capped)["status"] == "FAILED"
    assert mark(ids["TRANSFER_READY"])["status"] == "DELIVERED"
    for attempt in (2, 3):
        w.sql(
            f"update customer_notifications set next_attempt_at=now()-interval '1 second' where id='{capped}'"
        )
        dispatch()
        assert w.sql(
            f"select attempt from customer_notifications where id='{capped}'"
        ) == str(attempt)
    w.sql("""DROP TRIGGER delivery_outage ON notification_deliveries;
          update customer_notifications set next_attempt_at=now()-interval '1 second'
          where delivery_status='FAILED'""")
    simultaneous(2, lambda _: dispatch())
    dispatch()
    assert read(capped)["status"] == "FAILED"
    assert (
        w.sql(f"select attempt from customer_notifications where id='{capped}'") == "3"
    )
    assert read(recovered)["status"] == "DELIVERED"
    assert (
        w.sql(f"select attempt from customer_notifications where id='{recovered}'")
        == "2"
    )
    assert read(recovered)["acknowledged_at"] == ack["acknowledged_at"]
    assert check(submit(), 200) == ack
    assert (
        w.sql(
            "select count(distinct notification_id),count(*) from notification_deliveries"
        )
        == "4|4"
    )
    assert (
        w.sql("select count(*) from ledger_postings where posting_type='PAYMENT'")
        == "1"
    )
    assert (
        w.sql("""select count(*) from customer_notifications n where
        (select count(distinct aggregate_version) from outbox o
          where o.tenant_id=n.tenant_id and o.aggregate_id=n.id
           and o.event_type in ('notifications.requested.v1','notifications.status.v1'))<>n.version""")
        == "0"
    )
    assert (
        w.sql("""select count(*) from customer_notifications n where
        (select count(*) from audit_log a where a.tenant_id=n.tenant_id and
        a.resource_ref=n.id and a.action like 'notification.%')<>n.version""")
        == "0"
    )
    print(
        "PASS worker tenant fence, failed and delivered ack, retry cap, parallel recovery and durable delivery dedup"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with sandbox() as wallet:
        mapping = populate(wallet)
        original, replay = acknowledge(wallet, mapping["TRANSFER_POSTED"])
        deliver(wallet, mapping, original, replay)
        check_journal(wallet)
