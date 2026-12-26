"""Process one bounded batch of durable in-app deliveries."""

import argparse
import os
from uuid import UUID

import psycopg


def dispatch(dsn: str, tenant: UUID, batch: int) -> int:
    if not 1 <= batch <= 100:
        raise ValueError("Batch must be between 1 and 100")
    with psycopg.connect(dsn, connect_timeout=5) as db:
        db.execute("SET LOCAL statement_timeout = '30s'")
        db.execute("SET LOCAL lock_timeout = '5s'")
        db.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant),))
        return db.execute(
            "SELECT public.notification_dispatch(%s)", (batch,)
        ).fetchone()[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant", type=UUID, required=True)
    parser.add_argument("--batch", type=int, default=100)
    args = parser.parse_args()
    try:
        processed = dispatch(os.environ["NOTIFICATION_DSN"], args.tenant, args.batch)
    except (KeyError, ValueError, psycopg.Error):
        parser.exit(
            1,
            "Notification dispatch failed. Check worker credentials, tenant and batch.\n",
        )
    print(f"processed={processed}")


if __name__ == "__main__":
    main()
