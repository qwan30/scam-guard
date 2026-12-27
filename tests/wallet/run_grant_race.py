import time
from concurrent.futures import ThreadPoolExecutor

import psycopg

from run import check, check_journal, create, problem, release, send
from sandbox import T, U, sandbox


def wait_for_blocked(db, blocker, task):
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if task.done():
            raise AssertionError(task.result())
        db.execute("select pg_stat_clear_snapshot()")
        row = db.execute(
            "select pid from pg_stat_activity where %s = any(pg_blocking_pids(pid))",
            (blocker,),
        ).fetchone()
        if row:
            return row[0]
        time.sleep(0.01)
    raise AssertionError(f"No transaction queued behind {blocker}")


def race(w, approved, revoke_first):
    intent = approved.json()["transfer_id"]

    def revoke():
        return w.sql(f"""
            BEGIN;
            SET LOCAL app.tenant_id='{T}';
            SET LOCAL app.user_id='{U}';
            DO $$
            BEGIN
                PERFORM wallet_lock_plan('{intent}');
            EXCEPTION WHEN serialization_failure THEN
                PERFORM wallet_lock_plan('{intent}');
            END $$;
            UPDATE review_grants SET status='REVOKED', version=version+1
            WHERE tenant_id='{T}' AND intent_id='{intent}' AND status='ISSUED'
            RETURNING status;
            COMMIT;
        """)

    def confirm():
        return send(w, approved)

    first, second = (revoke, confirm) if revoke_first else (confirm, revoke)
    with ThreadPoolExecutor(2) as pool:
        with psycopg.connect(
            w.env["WALLET_DATABASE_URL"][5:],
            user=w.env["WALLET_DATABASE_USER"],
            password=w.env["WALLET_DATABASE_PASSWORD"],
        ) as db:
            db.execute(
                "select set_config('app.tenant_id',%s,true),set_config('app.user_id',%s,true)",
                (T, U),
            )
            db.execute("select wallet_lock_plan(%s)", (intent,))
            a = pool.submit(first)
            pid = wait_for_blocked(db, db.info.backend_pid, a)
            b = pool.submit(second)
            wait_for_blocked(db, pid, b)
        revoked, confirmed = (a, b) if revoke_first else (b, a)
        assert revoked.result() == ("REVOKED" if revoke_first else "")
        return confirmed.result()


def run(w):
    for scenario in ("expired", "revoke first", "confirm first"):
        approved = release(w, create(w, 4))
        intent = approved.json()["transfer_id"]
        if scenario == "expired":
            assert (
                w.sql(f"""
                UPDATE review_grants g SET expires_at=clock_timestamp()
                FROM transfer_intents i WHERE g.intent_id=i.id AND i.id='{intent}'
                AND g.status='ISSUED' RETURNING i.expires_at>clock_timestamp()
            """)
                == "t"
            )
            response = send(w, approved)
        else:
            response = race(w, approved, scenario == "revoke first")
        if scenario == "confirm first":
            assert check(response, 200)["state"] == "POSTED"
        else:
            problem(response, 409, "REEVALUATION_REQUIRED")
        outcome = w.sql(f"""
            SELECT status, consumed_at IS NOT NULL,
                (SELECT count(*) FROM ledger_postings WHERE transfer_id='{intent}')
            FROM review_grants WHERE intent_id='{intent}'
        """)
        assert (
            outcome
            == {
                "expired": "EXPIRED|f|0",
                "revoke first": "REVOKED|f|0",
                "confirm first": "CONSUMED|t|1",
            }[scenario]
        ), outcome
        print(f"PASS review grant {scenario} {outcome}")
    check_journal(w)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    with sandbox() as wallet:
        run(wallet)
