"""Tenant-bound read-only controls with optional observation recording."""

import json
from datetime import datetime, timezone
from pathlib import Path
from pipeline.provider import Statement, compare
import os
import sys
from uuid import UUID

import psycopg


def reconcile(url, tenant, password, *, projection=False, provider=None, target=None):
    tenant = UUID(tenant)
    with psycopg.connect(
        url, user=f"sg_reconcile_{tenant}", password=password, connect_timeout=5
    ) as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        db.execute("SET LOCAL TIME ZONE 'UTC'")
        db.execute("SET LOCAL statement_timeout='120s'")
        report = db.execute("SELECT public.reconcile_core(%s)", (tenant,)).fetchone()[0]
        if report["errors"]["balances"]:
            report["balance_rebuild"] = db.execute(
                "SELECT public.balance_rebuild_plan(%s)", (tenant,)
            ).fetchone()[0]
        report["scope"] = "core"
        if projection:
            live = db.execute("SELECT stream.reconcile_live(%s)", (tenant,)).fetchone()[
                0
            ]
            report["errors"].update(live.pop("errors"))
            report["live"] = live
            report["scope"] = "core_and_live_projection"
        if provider is not None:
            cutoff = datetime.fromisoformat(report["cutoff"])
            statement = Statement(*provider, tenant, cutoff)
            reversals = {
                original: (posting, posted)
                for original, posting, posted in db.execute(
                    "SELECT * FROM public.reconciliation_compensations(%s)", (tenant,)
                )
            }
            with db.cursor(name="payment_controls") as cur:
                cur.execute(
                    "SELECT * FROM public.reconciliation_payments(%s)", (tenant,)
                )
                result = compare(
                    cur, statement, cutoff, target=target, reversals=reversals
                )
            unmatched = len(result["exceptions"])
            if (
                result["matched"]
                + result["compensated"]
                + unmatched
                - result["issues"].get("PROVIDER_ONLY", 0)
                != report["payments"]
            ):
                raise ValueError("incomplete payment controls")
            report["provider"] = result
            report["errors"]["provider"] = unmatched
            report["scope"] += "_and_provider"
        return report


def record(url, tenant, password, run, report):
    tenant = UUID(tenant)
    with psycopg.connect(
        url, user=f"sg_observer_{tenant}", password=password, connect_timeout=5
    ) as db:
        db.execute("SET LOCAL lock_timeout='5s'")
        return db.execute(
            "SELECT public.record_observation(%s,%s,%s)",
            (tenant, run, psycopg.types.json.Jsonb(report)),
        ).fetchone()[0]


def observer_command(url, tenant, password, source=None, report=None):
    tenant = UUID(tenant)
    with psycopg.connect(
        url, user=f"sg_observer_{tenant}", password=password, connect_timeout=5
    ) as db:
        db.execute("SET LOCAL lock_timeout='5s'")
        if source is None:
            return db.execute(
                "SELECT public.process_reconciliation(%s)", (tenant,)
            ).fetchone()[0]
        return db.execute(
            "SELECT public.stage_reconciliation(%s,%s,%s)",
            (tenant, source, psycopg.types.json.Jsonb(report)),
        ).fetchone()[0]


def main():
    try:
        mode = os.environ.get("RECONCILE_WORKER")
        if mode not in (None, "once"):
            raise ValueError("unknown worker mode")
        scope = os.environ.get("RECONCILE_SCOPE", "core_and_live_projection")
        if scope not in ("core", "core_and_live_projection", "integrated"):
            raise ValueError("scope")
        provider = None
        if scope == "integrated":
            path = Path(os.environ["RECONCILE_STATEMENT"])
            provider = (
                path.read_bytes(),
                path.with_suffix(".sig").read_bytes(),
                bytes.fromhex(os.environ["RECONCILE_PUBLIC_KEY"]),
            )
        url = os.environ["RECONCILE_URL"]
        tenant = os.environ["RECONCILE_TENANT"]
        source = os.environ.get("RECONCILE_SOURCE_REF")
        if source is not None and (
            provider is None or "RECONCILE_RUN_ID" in os.environ
        ):
            raise ValueError("staging requires a new integrated report")
        target = os.environ.get("RECONCILE_SETTLEMENT_REF")
        if target is not None and (provider is None or source is None):
            raise ValueError("settlement proof requires staged integrated snapshot")
        if mode == "once":
            if (
                source is not None
                or "RECONCILE_RUN_ID" in os.environ
                or provider is not None
            ):
                raise ValueError("worker requires dedicated environment")
            job = observer_command(
                url, tenant, os.environ["RECONCILE_OBSERVER_PASSWORD"]
            )
            print(json.dumps(job, sort_keys=True))
            return int(job is not None and job["status"] != "COMPLETED")
        run = None
        report = None
        if "RECONCILE_RUN_ID" in os.environ:
            if provider is None:
                raise ValueError("integrated scope required")
            run = UUID(os.environ["RECONCILE_RUN_ID"])
            password = os.environ["RECONCILE_OBSERVER_PASSWORD"]
            with psycopg.connect(
                url,
                user=f"sg_observer_{UUID(tenant)}",
                password=password,
                connect_timeout=5,
            ) as db:
                report = db.execute(
                    "SELECT public.read_observation(%s,%s)", (UUID(tenant), run)
                ).fetchone()[0]
            if report is not None:
                original = Statement(
                    *provider, UUID(tenant), datetime.fromisoformat(report["cutoff"])
                )
                if original.digest != report["provider"]["statement_sha256"]:
                    raise ValueError("conflicting statement")
                report["observation"]["replayed"] = True
        if report is None:
            report = reconcile(
                url,
                tenant,
                os.environ["RECONCILE_PASSWORD"],
                projection=scope != "core",
                provider=provider,
                target=UUID(target) if target is not None else None,
            )
            if source is not None:
                pin = observer_command(
                    url,
                    tenant,
                    os.environ["RECONCILE_OBSERVER_PASSWORD"],
                    source,
                    report,
                )
                report["source"] = dict(
                    source_ref=source,
                    as_of=datetime.fromisoformat(report["cutoff"])
                    .astimezone(timezone.utc)
                    .isoformat()
                    .replace("+00:00", "Z"),
                    digest=pin,
                )
            if run is not None:
                pin = record(url, tenant, password, run, report)
                report["observation"] = dict(id=str(run), digest=pin, replayed=False)
    except (
        KeyError,
        ValueError,
        TypeError,
        RecursionError,
        OSError,
        OverflowError,
        psycopg.Error,
    ):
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
