"""Tenant-bound, read-only PostgreSQL ledger control totals."""

import json
import os
import sys
from uuid import UUID

import psycopg


def reconcile(url, tenant, password):
    tenant = UUID(tenant)
    with psycopg.connect(
        url, user=f"sg_reconcile_{tenant}", password=password, connect_timeout=5
    ) as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        db.execute("SET LOCAL TIME ZONE 'UTC'")
        db.execute("SET LOCAL statement_timeout='120s'")
        return db.execute("SELECT public.reconcile_core(%s)", (tenant,)).fetchone()[0]


def main():
    try:
        report = reconcile(
            os.environ["RECONCILE_URL"],
            os.environ["RECONCILE_TENANT"],
            os.environ["RECONCILE_PASSWORD"],
        )
    except (KeyError, ValueError, psycopg.Error):
        print("Reconciliation unavailable", file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return int(
        any(report["errors"].values())
        or not report["accounts"]
        or not report["postings"]
    )


if __name__ == "__main__":
    raise SystemExit(main())
