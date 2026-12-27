"""RC-T02. Damage one derived balance per disposable TLS wallet."""

import argparse
import json
from pathlib import Path

from run import check, check_journal, create, path, problem, send
from sandbox import PAYER, T, U, sandbox, uid

FAULTS = {
    "missing": "DELETE FROM account_balance_snapshots",
    "corrupt": "UPDATE account_balance_snapshots SET materialized_balance_minor=materialized_balance_minor+1",
    "stale": "UPDATE account_balance_snapshots SET as_of_posting_seq=as_of_posting_seq-1",
    "unhealthy": "UPDATE account_balance_snapshots SET reconciliation_status='DIVERGED'",
}
SIDES = {
    "payer": (U, PAYER),
    "receiver": (U[:-1] + "2", "30000000-0000-4000-8000-000000000001"),
}
TABLES = (
    "accounts",
    "account_balance_snapshots",
    "ledger_postings",
    "ledger_entries",
    "account_ledger_changes",
    "transfer_intents",
    "payment_authorizations",
    "wallet_keys",
    "wallet_results",
    "idempotency_keys",
    "outbox",
    "audit_log",
    "customer_notifications",
)


def snapshot(w):
    fields = ", ".join(
        f"""'{table}', (SELECT encode(sha256(convert_to(
            coalesce(jsonb_agg(to_jsonb(r) ORDER BY to_jsonb(r)), '[]')::text, 'UTF8'
        )), 'hex') FROM {table} r)"""
        for table in TABLES
    )
    result = json.loads(w.sql(f"SELECT jsonb_build_object({fields})"))
    assert set(result) == set(TABLES)
    return result


def exercise(w, side, fault):
    owner, account = SIDES[side]
    other = next(user for user, _ in SIDES.values() if user != owner)
    assert check(send(w, create(w)), 200)["state"] == "POSTED"
    intent = create(w)
    initial = check(w.call(path(intent)), 200)
    assert initial["state"] == "ALLOW_READY" and "CONFIRM" in initial["allowed_actions"]

    def accounts(user, tenant=T):
        return w.call("/wallet/accounts", token=w.token(user=user, tenant=tenant))

    assert account in {a["account_id"] for a in check(accounts(owner), 200)["items"]}
    unaffected = check(accounts(other), 200)["items"]
    neighbor = T[:-1] + "2"
    isolated = check(accounts(owner, neighbor), 200)["items"]
    assert account in {a["account_id"] for a in isolated}
    check_journal(w)
    changed = w.sql(f"""{FAULTS[fault]}
        WHERE tenant_id='{T}' AND account_id='{account}' AND currency='VND'
        RETURNING account_id""")
    assert changed == account
    before = snapshot(w)
    problem(accounts(owner), 503, "LEDGER_RECONCILIATION_REQUIRED")
    assert check(accounts(other), 200)["items"] == unaffected
    assert check(accounts(owner, neighbor), 200)["items"] == isolated
    key = uid()
    for _ in range(2):
        problem(send(w, intent, key=key), 503, "LEDGER_RECONCILIATION_REQUIRED")
        assert check(w.call(path(intent)), 200) == initial
        after = snapshot(w)
        diff = [name for name in TABLES if before[name] != after[name]]
        assert not diff, (side, fault, diff)

    try:
        w.sql(Path(__file__).with_name("invariants.sql").read_text())
    except AssertionError as failure:
        if "account balance invariant failed" not in str(failure):
            raise
    else:
        raise AssertionError(f"Journal accepted {side} {fault} snapshot")
    print(
        f"PASS RC-T02 {side} {fault} snapshot, scoped read and two same-key confirms blocked with 503, unchanged financial state and independent journal rejection"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    parser = argparse.ArgumentParser()
    parser.add_argument("--side", choices=SIDES)
    parser.add_argument("--fault", choices=FAULTS)
    args = parser.parse_args()
    for side in [args.side] if args.side else SIDES:
        for fault in [args.fault] if args.fault else FAULTS:
            print("Checking RC-T02", side, fault, flush=True)
            with sandbox(tls=True) as wallet:
                exercise(wallet, side, fault)
