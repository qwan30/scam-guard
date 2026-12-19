"""Live evidence binding, revision, supersession and withdrawal checks."""

from pathlib import Path
import secrets
from uuid import UUID

from run_purge import login
from run_worker import Worker, derive, submit
from run_upload import PNG, T, U, expect, grant, rejected, sandbox, simultaneous, uid
from run import (
    OPENAPI,
    Draft202012Validator,
    check,
    check_journal,
    create,
    path,
    problem,
    send,
)

BIND = "evidence-bindings"


def evidence(w, worker, consent):
    eid = submit(w, consent, PNG)
    token = worker.job(eid, "claim")["token"]
    assert worker.job(eid, "scan_clean", token)["status"] == "PROCESSING"
    detail = derive(
        dict(
            words=[dict(text="OTP", box=[0, 0, 2, 3], confidence=0.95)],
            qr=["https://fraud.invalid/"],
        ),
        worker.secret,
        T,
    )
    assert worker.job(eid, "ready", token, detail)["status"] == "READY"
    return dict(
        consent_id=consent, evidence_id=eid, evidence_revision=1, intent_version=1
    )


def read(w, r):
    current = w.call(path(r))
    check(current, 200)
    return current


def field(w, r, name):
    intent = UUID(r.json()["transfer_id"])
    return w.sql(
        f"SELECT {name} FROM transfer_intents WHERE tenant_id='{T}' AND id='{intent}'"
    )


def bind(w, r, body):
    op_key = uid()
    before = field(w, r, "intent_hash")
    replies = simultaneous(3, lambda _: send(w, r, BIND, body, key=op_key))
    linked = replies[0]
    data = check(linked, 200)
    assert all(check(x, 200) == data for x in replies)
    assert sum(x.headers["Idempotency-Replayed"] == "false" for x in replies) == 1
    problem(
        send(w, r, BIND, dict(body, evidence_revision=2), key=op_key),
        409,
        "IDEMPOTENCY_CONFLICT",
    )
    assert data["status"] == "CANDIDATE"
    assert data["transfer_id"] == r.json()["transfer_id"]
    assert data["intent_version"] == r.json()["intent_version"] + 1
    assert data["state_version"] == r.json()["state_version"] + 1
    assert linked.headers["ETag"] == f'"{data["state_version"]}"'
    assert field(w, r, "intent_hash") != before
    assert field(w, r, "current_decision_id IS NULL") == "t"
    return linked


def run(w, worker):
    consent = grant(w)
    body = evidence(w, worker, consent)
    first = create(w)
    outsiders = [w.token(user=U[:-1] + "2"), w.token(tenant=T[:-1] + "2")]
    for token in outsiders:
        assert send(w, first, BIND, body, token=token).status_code in (403, 404)
    wrong = grant(w, "PAYEE_CHECK")
    problem(send(w, first, BIND, dict(body, consent_id=wrong)), 403, "FORBIDDEN")
    problem(
        send(w, first, BIND, dict(body, evidence_revision=2)), 409, "STATE_CONFLICT"
    )
    problem(send(w, first, BIND, dict(body, intent_version=2)), 412, "VERSION_CONFLICT")
    problem(send(w, first, BIND, body, tag='"99"'), 412, "VERSION_CONFLICT")

    linked = bind(w, first, body)
    problem(send(w, first), 412, "VERSION_CONFLICT")
    check(send(w, linked, "reevaluate"), 202)
    fresh = read(w, first)
    assert fresh.json()["intent_version"] == 2
    assert fresh.json()["decision_id"] != first.json()["decision_id"]
    assert fresh.json()["action"] == "ALLOW"
    assert check(send(w, fresh), 200)["state"] == "POSTED"
    rejected(send(w, read(w, first), BIND, dict(body, intent_version=2)))

    body = evidence(w, worker, consent)
    held = create(w, 4)
    deadline = field(w, held, "hold_deadline")
    assert deadline
    bind(w, held, body)
    renewed = read(w, held)
    assert renewed.json()["action"] == "HOLD"
    assert renewed.json()["decision_id"] != held.json()["decision_id"]
    assert field(w, held, "hold_deadline") == deadline
    second = create(w)
    candidate = bind(w, second, body)
    active = read(w, second)
    route = BIND + "/" + str(UUID(candidate.json()["binding_id"])) + "/revoke"
    for token in outsiders:
        assert send(w, active, route, token=token).status_code in (403, 404)
    rejected(send(w, renewed, route))
    before = field(w, second, "intent_hash")
    key = uid()
    revoked = send(w, active, route, key=key)
    data = expect(revoked, 200)
    Draft202012Validator(OPENAPI["components"]["schemas"]["Revocation"]).validate(data)
    assert data["status"] == "REVOKED" and data["intent_version"] == 3
    assert data["binding_id"] == candidate.json()["binding_id"]
    assert field(w, second, "intent_hash") != before
    assert expect(send(w, active, route, key=key), 200) == data
    problem(send(w, active), 412, "VERSION_CONFLICT")
    rejected(w.call("/evidence/" + body["evidence_id"]))
    assert field(w, held, "intent_version") == "3"
    assert field(w, held, "hold_deadline") == deadline
    assert read(w, held).json()["action"] == "HOLD"

    interrupted = create(w)
    link = bind(w, interrupted, evidence(w, worker, consent))
    tid = UUID(link.json()["transfer_id"])
    w.sql(f"""
        CREATE FUNCTION interrupt_binding_eval() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER AS $$
        BEGIN
            UPDATE authority_epochs SET epoch=epoch+1 WHERE tenant_id=new.tenant_id AND resource_type='POLICY';
            RETURN new;
        END $$;
        CREATE CONSTRAINT TRIGGER change_policy AFTER UPDATE ON transfer_intents
        DEFERRABLE INITIALLY DEFERRED FOR EACH ROW WHEN (new.id='{tid}' AND new.state='EVALUATING')
        EXECUTE FUNCTION interrupt_binding_eval()
    """)
    stale = read(w, interrupted)
    assert stale.json()["state"] == "RETRY_REQUIRED" and stale.json()["action"] is None
    w.sql("DROP TRIGGER change_policy ON transfer_intents")
    check(send(w, stale, "reevaluate"), 202)
    assert read(w, interrupted).json()["action"] == "ALLOW"

    interrupted = create(w)
    link = bind(w, interrupted, evidence(w, worker, consent))
    tid = UUID(link.json()["transfer_id"])
    w.sql(f"""
        CREATE FUNCTION abort_binding_eval() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'REEVALUATION_REQUIRED';
        END $$;
        CREATE TRIGGER abort_eval BEFORE INSERT ON risk_decisions
        FOR EACH ROW WHEN (new.intent_id='{tid}') EXECUTE FUNCTION abort_binding_eval()
    """)
    problem(w.call(path(interrupted)), 409, "REEVALUATION_REQUIRED")
    w.sql("DROP TRIGGER abort_eval ON risk_decisions")
    assert field(w, interrupted, "state") == "EVALUATING"
    recovered = simultaneous(3, lambda _: read(w, interrupted))
    assert len({x.json()["decision_id"] for x in recovered}) == 1
    assert recovered[0].json()["action"] == "ALLOW"
    bid = UUID(link.json()["binding_id"])
    w.sql(
        f"UPDATE evidence_bindings SET valid_to=clock_timestamp() WHERE tenant_id='{T}' AND id='{bid}'"
    )
    problem(send(w, recovered[0]), 409, "REEVALUATION_REQUIRED")
    with login(w, "purge") as purge, purge.transaction():
        purge.execute("SELECT set_config('app.tenant_id',%s,true)", (T,))
        assert purge.execute("SELECT expire_bindings()").fetchone()[0] == 1
        assert purge.execute("SELECT expire_bindings()").fetchone()[0] == 0
    assert (
        w.sql(f"SELECT binding_status FROM evidence_bindings WHERE id='{bid}'")
        == "EXPIRED"
    )
    assert read(w, interrupted).json()["intent_version"] == 3

    pending = create(w)
    bind(w, pending, evidence(w, worker, consent))
    approved = read(w, pending)
    check(w.call(f"/consents/{consent}/withdraw", key=uid(), tag='"1"'), 200)
    assert (
        w.sql(f"SELECT disposition FROM binding_tombstones WHERE id='{bid}'")
        == "EXPIRED"
    )
    problem(send(w, approved), 412, "VERSION_CONFLICT")
    assert read(w, pending).json()["intent_version"] == 3
    assert field(w, first, "state") == "POSTED"
    assert field(w, first, "intent_version") == "2"
    check_journal(w)
    print(
        "PASS evidence binding ACL, retries, decision refresh, candidate posting, shared revoke, policy change, interrupted recovery, expiry, HELD deadline and withdrawal"
    )


if __name__ == "__main__":
    with sandbox(tls=True) as wallet, login(wallet, "evidence") as conn:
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
