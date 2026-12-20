"""Exercise policy changes without changing recipient identity."""

from run import T, check, create, path, problem, sandbox, send, check_journal


def run(w):
    def change(signal):
        w.sql(f"""BEGIN;
            SET LOCAL app.tenant_id='{T}';
            UPDATE authority_epochs SET sandbox_signal='{signal}'
            WHERE tenant_id='{T}' AND resource_type='RECIPIENT'
            AND resource_id='40000000-0000-4000-8000-000000000001';
            COMMIT;""")

    initial = create(w)
    assert initial.json()["action"] == "ALLOW"
    change("RESTRICTED")
    problem(send(w, initial), 409, "REEVALUATION_REQUIRED")
    stale = w.call(path(initial))
    assert check(stale, 200)["state"] == "RETRY_REQUIRED"
    check(send(w, stale, "reevaluate"), 202)
    assert check(w.call(path(initial)), 200)["action"] == "DENY"
    change("MISSING")
    missing = create(w)
    assert (
        missing.json()["state"] == "RETRY_REQUIRED" and missing.json()["action"] is None
    )
    change("CHECK_IDENTITY")
    assert create(w).json()["action"] == "STEP_UP"
    change("CLEAR")
    assert check(send(w, create(w)), 200)["state"] == "POSTED"
    check_journal(w)
    print(
        "PASS policy changes fence existing decisions and re-evaluate the same recipient without ID-derived actions"
    )


if __name__ == "__main__":
    with sandbox(tls=True) as wallet:
        run(wallet)
