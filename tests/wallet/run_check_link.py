"""Verify Protect check links against TLS Core and live PostgreSQL."""

import secrets
from uuid import UUID

import requests
from run import check, check_journal, create, problem, send, simultaneous
from run_evidence_requests import Worker, evidence, grant, login
from run_incidents import payments
from sandbox import T, U, sandbox, uid
from pipeline.evidence.checks import CheckWorker


def verify(w):
    before = payments(w)
    consent = grant(w)
    with login(w, "evidence") as conn:
        image = Worker(
            conn, T, w.env["WALLET_OBJECT_ROOT"], secrets.token_bytes(32), None
        )
        eid = evidence(w, image, consent)["evidence_id"]

    def submit(**source):
        return check(
            w.call("/scam-checks", dict(consent_id=consent, **source), key=uid()), 202
        )["id"]

    job = submit(evidence_ids=[eid])
    first = create(w)
    tid = str(UUID(first.json()["transfer_id"]))
    tag = first.headers["ETag"]

    def link(key=None, version=tag, token=None, jid=job, transfer=tid):
        headers = {
            "Authorization": "Bearer " + (token or w.token()),
            "X-Request-ID": uid(),
        }
        if key:
            headers.update({"Idempotency-Key": key, "If-Match": version})
        return requests.request(
            "POST" if key else "GET",
            w.url.removesuffix("/api/v1")
            + f"/internal/protect/transfers/{transfer}/checks/{jid}",
            headers=headers,
            verify=w.verify,
            timeout=20,
        )

    queued = uid()
    assert link(queued).status_code == 409
    with login(w, "check") as conn:
        worker = CheckWorker(conn, T)
        assert worker.step() == "READY"
        text = submit(text="OTP")
        assert worker.step() == "READY"
    assert link(uid(), jid=text).status_code == 409
    for token in (w.token(user=U[:-1] + "2"), w.token(tenant=T[:-1] + "2")):
        for k in (None, uid()):
            assert link(k, token=token).status_code == 404
    stale = uid()
    assert link(stale, '"99"').status_code == 412
    retry = link(stale)
    assert (
        retry.status_code == 409
        and retry.json()["error_code"] == "IDEMPOTENCY_CONFLICT"
    ), retry.status_code
    rejected = link(queued)
    assert (
        rejected.status_code == 409
        and rejected.headers["Idempotency-Replayed"] == "true"
    )
    assert link().json()["status"] == "UNLINKED"
    print(
        "PASS text-only and outsiders denied, terminal rejected keys cannot bind after readiness or changed If-Match"
    )
    key = uid()
    replies = simultaneous(3, lambda _: link(key))
    assert all(r.status_code == 200 and r.json() == replies[0].json() for r in replies)
    assert sum(r.headers["Idempotency-Replayed"] == "false" for r in replies) == 1
    assert link().json()["status"] == "LINKED"
    problem(send(w, first), 412, "VERSION_CONFLICT")
    fresh = check(w.call("/transfers/" + tid), 200)
    assert (
        fresh["intent_version"] == 2
        and fresh["decision_id"] != first.json()["decision_id"]
    )
    print(
        "PASS concurrent link retries yield one binding and invalidate the original confirmation"
    )
    other = create(w)
    other_id = str(UUID(other.json()["transfer_id"]))

    def race(index):
        if index == 0:
            return w.call(f"/consents/{consent}/withdraw", key=uid(), tag='"1"')
        return link(
            uid() if index == 1 else None, other.headers["ETag"], transfer=other_id
        )

    withdrawn, mutation, view = simultaneous(3, race)
    check(withdrawn, 200)
    assert mutation.status_code in (200, 403, 404, 410), mutation.status_code
    assert view.status_code in (200, 404, 410), view.status_code
    assert (
        w.sql(
            f"select count(*) from evidence_bindings where tenant_id='{T}' and evidence_id='{eid}' and binding_status='ACTIVE'"
        )
        == "0"
    )
    print("PASS concurrent consent withdrawal, link and status leave no active binding")
    for k in (key, uid(), None):
        assert link(k).status_code == 404
    after = check(w.call("/transfers/" + tid), 200)
    assert after["intent_version"] == 3 and after["decision_id"] != fresh["decision_id"]
    assert payments(w) == before
    check_journal(w)
    print(
        "PASS withdrawal hides the link and replay, fences the second decision and leaves zero postings"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with sandbox(tls=True) as wallet:
        verify(wallet)
