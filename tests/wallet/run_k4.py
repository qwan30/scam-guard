"""K4 fault drill against the disposable wallet database only."""

import time

from run import T, check, control, create, path, problem, sandbox, send, uid


def verify(w):
    def payments():
        return int(
            w.sql(
                f"SELECT count(*) FROM ledger_postings WHERE tenant_id='{T}' AND posting_type='PAYMENT'"
            )
        )

    assert payments() == 0
    for recipient, status in [(6, "RETRY_REQUIRED"), (8, "UNAVAILABLE")]:
        result = create(w, recipient)
        body = result.json()
        assert (
            body["operational_status"] == status and body["state"] == "RETRY_REQUIRED"
        )
        assert body["action"] is None and "X-Control-Nonce" not in result.headers
        stored = check(w.call(path(result)), 200)
        assert stored["decision_id"] == body["decision_id"] and stored["action"] is None
        assert "CONFIRM" not in stored["allowed_actions"]
        assert (
            w.sql(f"""SELECT count(*) FROM risk_decisions WHERE tenant_id='{T}' AND id='{body["decision_id"]}'
            AND operational_status='{status}' AND action IS NULL AND envelope->'action'='null'::jsonb""")
            == "1"
        )
        problem(
            send(
                w,
                result,
                body=dict(
                    decision_id=body["decision_id"], intent_version=1, nonce="unused"
                ),
            ),
            409,
            "STATE_CONFLICT",
        )
    assert payments() == 0
    print(
        "PASS K4 missing and offline signals persist explicit null actions, deny confirmation and leave ledger untouched"
    )

    original = create(w)
    intent = original.json()["transfer_id"]
    retry_key = uid()

    def decisions():
        return w.sql(f"SELECT count(*) FROM risk_decisions WHERE tenant_id='{T}'")

    before = decisions()
    w.sql("""CREATE FUNCTION reject_decision() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'fixture persistence outage' USING ERRCODE='08006'; END $$;
        CREATE TRIGGER persistence_outage BEFORE INSERT ON risk_decisions
        FOR EACH ROW EXECUTE FUNCTION reject_decision()""")
    try:
        failed = send(w, original, "reevaluate", key=retry_key)
        problem(failed, 503, "OUTCOME_UNKNOWN")
        assert "action" not in failed.json() and "X-Control-Nonce" not in failed.headers
    finally:
        w.sql("DROP TRIGGER persistence_outage ON risk_decisions")
    assert decisions() == before and payments() == 0
    observed = check(w.call(path(original)), 200)
    assert observed["state"] == "EVALUATING" and "action" not in observed
    assert observed["transfer_id"] == intent
    problem(
        send(w, original, "reevaluate", key=retry_key), 409, "OPERATION_IN_PROGRESS"
    )
    time.sleep(31)
    recovered = check(send(w, original, "reevaluate", key=retry_key), 202)
    assert check(send(w, original, "reevaluate", key=retry_key), 202) == recovered
    assert decisions() == str(int(before) + 1) and payments() == 0
    assert (
        check(w.call(path(original)), 200)["decision_id"]
        != original.json()["decision_id"]
    )
    print(
        "PASS K4 persistence fault returns 503, no new decision, GET and fenced same-key reevaluation after lease"
    )

    warning = create(w, 7)
    assert (
        warning.json()["operational_status"] == "DEGRADED"
        and warning.json()["action"] == "WARN"
    )
    assert (
        w.sql(
            f"""SELECT envelope->>'fallback_rule_id' FROM risk_decisions WHERE tenant_id='{T}' AND id='{warning.json()["decision_id"]}'"""
        )
        == "sandbox-warn-v1"
    )
    problem(send(w, warning), 422, "CONTROL_INCOMPLETE")
    completed = check(
        send(
            w,
            warning,
            "warning-acknowledgements",
            control(warning) | {"acknowledged": True},
        ),
        200,
    )
    current = w.call(path(warning))
    check(current, 200)
    payload = control(current) | {"completion_ids": [completed["completion_id"]]}
    key = uid()
    try:
        w.sql(
            "ALTER ROLE sandbox_api NOLOGIN; SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename='sandbox_api'"
        )
        failed = send(w, current, body=payload, key=key)
        problem(failed, 503, "DEPENDENCY_UNAVAILABLE")
        assert failed.json()["retryable"] and "action" not in failed.json()
        assert "X-Control-Nonce" not in failed.headers
        assert payments() == 0
    finally:
        w.sql("ALTER ROLE sandbox_api LOGIN")
    restored = check(w.call(path(warning)), 200)
    assert (
        restored["decision_id"] == current.json()["decision_id"]
        and "CONFIRM" in restored["allowed_actions"]
    )
    posted = check(send(w, current, body=payload, key=key), 200)
    assert posted["state"] == "POSTED"
    assert check(send(w, current, body=payload, key=key), 200) == posted
    assert payments() == 1
    print(
        "PASS K4 degraded warning requires acknowledgment, DB outage returns 503, GET before retry, same-key replay and one posting"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with sandbox() as wallet:
        verify(wallet)
