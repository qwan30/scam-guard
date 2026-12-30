import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys

import psycopg

sys.path.insert(0, str(Path.cwd()))
from pipeline.reconcile import reconcile
from run import T, PAYER, create, check, problem, send, sandbox


def run(w):
    password = secrets.token_hex(32)
    role = "sg_reconcile_" + T
    url = w.env["WALLET_DATABASE_URL"][5:]
    w.sql(
        f"""CREATE ROLE "{role}" LOGIN PASSWORD '{password}' IN ROLE sentinel_reconcile"""
    )
    assert check(send(w, create(w)), 200)["state"] == "POSTED"
    affected_events = int(
        w.sql(
            f"SELECT count(*) FROM outbox WHERE tenant_id='{T}' AND aggregate_id='{PAYER}' AND event_type='account.ledger.changed.v1'"
        )
    )

    def report():
        return reconcile(url, T, password)

    initial = report()
    print(initial)
    assert initial["payments"] == 1 and not any(initial["errors"].values())
    with psycopg.connect(url, user=role, password=password, autocommit=True) as db:
        for sql in [
            "SELECT * FROM ledger_entries",
            "DELETE FROM ledger_postings",
            "SELECT reconcile_core('00000000-0000-4000-8000-000000000002')",
        ]:
            try:
                db.execute(sql)
            except (
                psycopg.errors.InsufficientPrivilege,
                psycopg.errors.RaiseException,
            ):
                continue
            raise AssertionError(sql)
    env = os.environ | dict(
        RECONCILE_SCOPE="core",
        RECONCILE_URL=url,
        RECONCILE_TENANT=T,
        RECONCILE_PASSWORD=password,
    )

    default_env = env.copy()
    del default_env["RECONCILE_SCOPE"]
    unavailable = subprocess.run(
        [sys.executable, "-m", "pipeline.reconcile"],
        env=default_env,
        capture_output=True,
    )
    assert unavailable.returncode == 2 and not unavailable.stdout
    assert unavailable.stderr.strip() == b"Reconciliation unavailable"
    print("PASS absent stream installation cannot silently fall back to Core")

    def cli(expected):
        p = subprocess.run(
            [sys.executable, "-m", "pipeline.reconcile"],
            env=env,
            capture_output=True,
            check=False,
        )
        assert p.returncode == expected
        return json.loads(p.stdout)

    assert cli(0)["totals"] == initial["totals"]
    w.sql(
        f"UPDATE decision_dependencies SET destination_account_id='{PAYER}' WHERE tenant_id='{T}' AND resource_type='RECIPIENT'"
    )
    assert cli(1)["errors"]["payments"] == 1
    w.sql(
        f"""UPDATE decision_dependencies SET destination_account_id=(SELECT e.account_id FROM ledger_entries e JOIN ledger_postings p ON p.id=e.posting_id AND p.tenant_id=e.tenant_id WHERE p.tenant_id='{T}' AND p.posting_type='PAYMENT' AND e.direction='CREDIT') WHERE tenant_id='{T}' AND resource_type='RECIPIENT'"""
    )
    assert not any(report()["errors"].values())
    w.sql(
        f"""UPDATE wallet_results SET response=jsonb_set(response,'{{amount_minor}}','5001') WHERE tenant_id='{T}' AND response ? 'receipt_id'"""
    )
    assert cli(1)["errors"]["payments"] == 1
    w.sql(
        f"""UPDATE wallet_results SET response=jsonb_set(response,'{{amount_minor}}','5000') WHERE tenant_id='{T}' AND response ? 'receipt_id'"""
    )
    assert not any(report()["errors"].values())
    w.sql(
        f"""UPDATE outbox SET aggregate_version=aggregate_version+10 WHERE tenant_id='{T}' AND aggregate_id='{PAYER}' AND event_type='account.ledger.changed.v1'"""
    )
    errors = cli(1)["errors"]
    assert errors["extra_events"] == errors["missing_events"] == affected_events
    w.sql(
        f"""UPDATE outbox SET aggregate_version=aggregate_version-10 WHERE tenant_id='{T}' AND aggregate_id='{PAYER}' AND event_type='account.ledger.changed.v1'"""
    )
    assert not any(report()["errors"].values())
    print("PASS historical destination, receipt amount and outbox sequence corruption")
    make = shutil.which("make") or shutil.which("mingw32-make")
    if make:
        result = subprocess.run(
            [make, "-s", "reconcile"],
            env=env | {"PYTHON": '"' + sys.executable + '"'},
            capture_output=True,
        )
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["totals"] == initial["totals"]
        print("PASS make reconcile")
    where = f"tenant_id='{T}' AND account_id='{PAYER}'"
    corrupt, missing = create(w), create(w)

    def blocked(request):
        problem(send(w, request), 503, "LEDGER_RECONCILIATION_REQUIRED")
        assert (
            w.sql(
                f"SELECT count(*) FROM ledger_postings WHERE tenant_id='{T}' AND transfer_id='{request.json()['transfer_id']}'"
            )
            == "0"
        )
        assert report()["totals"] == initial["totals"]

    w.sql(
        f"UPDATE account_balance_snapshots SET materialized_balance_minor=materialized_balance_minor+1 WHERE {where}"
    )
    assert cli(1)["errors"]["balances"] == 1
    blocked(corrupt)
    w.sql(f"DELETE FROM account_balance_snapshots WHERE {where}")
    assert report()["errors"]["balances"] == 1
    blocked(missing)
    print("PASS corrupted and missing balance block confirmation without a posting")
    w.sql(
        f"DELETE FROM outbox WHERE tenant_id='{T}' AND event_type='payments.posted.v1'"
    )
    assert report()["errors"]["missing_events"] == initial["postings"]
    print(
        "PASS scoped control totals, least privilege, CLI exit codes, corrupted and missing balance, missing outbox"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with sandbox() as wallet:
        run(wallet)
