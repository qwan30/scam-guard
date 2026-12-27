"""G10, G20, G07 through TLS Core, PostgreSQL and scoped worker transactions."""

import os
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import psycopg
import requests
from run import check, check_journal, problem
from run_evidence_requests import Worker, evidence, grant, login, race
from run_incidents import payments
from sandbox import T, U, sandbox, uid
from pipeline.evidence.checks import CheckWorker

PATH = "/scam-checks"


def verify(w):
    before = payments(w)
    consent = grant(w)
    body = dict(
        consent_id=consent, text="Gửi mã OTP 456789 để nhận tiền. CANARY_PRIVATE_937"
    )

    def submit(item=body, key=None):
        return w.call(PATH, item, key=key or uid())

    def read(jid):
        return check(w.call(PATH + "/" + jid), 200)

    def cancel(jid, version, key):
        return requests.post(
            w.url.removesuffix("/api/v1")
            + "/internal/protect/scam-checks/"
            + jid
            + "/cancel",
            headers={
                "Authorization": "Bearer " + w.token(),
                "X-Request-ID": uid(),
                "Idempotency-Key": key,
                "If-Match": f'"{version}"',
            },
            verify=w.verify,
            timeout=15,
        )

    problem(submit(dict(consent_id=consent)), 400, "MALFORMED_REQUEST")
    problem(submit(dict(body, text="  ")), 400, "MALFORMED_REQUEST")
    problem(submit(dict(body, evidence_ids=[uid()])), 404, "RESOURCE_NOT_FOUND")
    jid, key = race(lambda k: submit(key=k), 202, "QUEUED", 1)
    problem(submit(dict(body, text="other"), key), 409, "IDEMPOTENCY_CONFLICT")
    for token in (w.token(user=U[:-1] + "2"), w.token(tenant=T[:-1] + "2")):
        problem(w.call(PATH + "/" + jid, token=token), 404, "RESOURCE_NOT_FOUND")
    with login(w, "check") as conn:
        worker = CheckWorker(conn, T)
        try:
            CheckWorker(conn, T[:-1] + "2").step()
        except psycopg.Error as error:
            assert "FORBIDDEN" in str(error)
        else:
            raise AssertionError("Tenant switch accepted")
        assert worker.step() == "READY"
        result = read(jid)
        assert result == dict(
            id=jid,
            status="READY",
            version=3,
            label="SUSPICIOUS",
            advice_key="VERIFY_OTP",
        ), result
        assert check(submit(key=key), 202)["status"] == "QUEUED"
        for table in (
            "scam_checks",
            "outbox",
            "wallet_results",
            "audit_log",
            "idempotency_keys",
        ):
            assert "CANARY_PRIVATE_937" not in w.sql(
                f"select row_to_json(t) from {table} t"
            )
        print(
            "PASS owner isolation, consent, scoped login, concurrent submission and redacted OTP advice"
        )
        pending = check(submit(), 202)["id"]
        lease = uuid4()
        claimed = worker.query("select * from scam_claim(%s)", (lease,))
        assert str(claimed[0]) == pending and claimed[1] == 2
        assert cancel(pending, 1, uid()).status_code == 412
        cancel_key = uid()
        for _ in range(2):
            response = cancel(pending, 2, cancel_key)
            assert (
                response.status_code == 200 and response.json()["status"] == "CANCELLED"
            ), response.text
        finish = "select scam_finish(%s,%s,%s,%s,%s)"
        assert (
            worker.query(finish, (pending, lease, 2, "SUSPICIOUS", "VERIFY_OTP"))[0]
            != "OK"
        )
        assert read(pending)["status"] == "CANCELLED"
        exhausted = check(submit(), 202)["id"]
        first = uuid4()
        for attempt in range(3):
            current = first if attempt == 0 else uuid4()
            row = worker.query("select * from scam_claim(%s)", (current,))
            assert str(row[0]) == exhausted and row[1] == 2
            assert worker.query("select * from scam_claim(%s)", (current,)) == row
            if attempt:
                assert (
                    worker.query(
                        finish, (exhausted, first, 2, "SUSPICIOUS", "VERIFY_OTP")
                    )[0]
                    != "OK"
                )
            w.sql(
                f"update scam_checks set lease_until=clock_timestamp() where id='{exhausted}'"
            )
        assert worker.step() is None
        assert read(exhausted)["status"] == "FAILED"
        expired = check(submit(), 202)["id"]
        assert worker.query("select * from scam_claim(%s)", (first,)) is None
        print(
            "PASS reclaimed and exhausted leases reject stale completion and token reuse"
        )
        w.sql(f"update scam_checks set deadline=clock_timestamp() where id='{expired}'")
        problem(w.call(PATH + "/" + expired), 410, "RESOURCE_EXPIRED")
        assert worker.expire() == 1 and worker.expire() == 0
        assert read(expired)["status"] == "EXPIRED"
        print(
            "PASS stale cancellation, cancel replay, late worker rejection and deadline sweep"
        )
        with login(w, "evidence") as image_conn:
            image_worker = Worker(
                image_conn,
                T,
                w.env["WALLET_OBJECT_ROOT"],
                secrets.token_bytes(32),
                None,
            )
            eid = evidence(w, image_worker, consent)["evidence_id"]
        image = check(submit(dict(consent_id=consent, evidence_ids=[eid])), 202)["id"]
        assert worker.step() == "READY"
        assert read(image)["label"] == "SUSPICIOUS", read(image)
        combined = check(submit(dict(body, evidence_ids=[eid])), 202)["id"]
        assert worker.step() == "READY" and read(combined)["status"] == "READY"
        check(w.call(f"/consents/{consent}/withdraw", key=uid(), tag='"1"'), 200)
        for job in (jid, image, combined):
            receipt = read(job)
            assert receipt["status"] == "EXPIRED" and set(receipt) == {
                "status",
                "version",
                "id",
            }
        problem(submit(key=key), 403, "FORBIDDEN")
        assert worker.step() is None
    assert payments(w) == before
    check_journal(w)
    print(
        "PASS image and mixed checks, withdrawal, safe expired receipts and unchanged postings"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    if os.environ.get("PG_BIN"):
        from run_restart_native import run

        with TemporaryDirectory() as folder:
            run(Path(folder), verify)
    else:
        with sandbox(tls=True) as wallet:
            verify(wallet)
