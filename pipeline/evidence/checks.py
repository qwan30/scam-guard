"""Tenant-scoped sandbox Scam Check worker. Only bounded indicators cross the queue."""

import argparse
import os
import signal
import sys
from threading import Event
from uuid import UUID, uuid4

import psycopg


INDICATORS = ("PASSWORD", "OTP", "TRANSFER", "URGENCY", "LINK")


def assess(codes, uncertain):
    signals = set(codes)
    flagged = "FLAGGED" in signals
    signals.discard("FLAGGED")
    if signals.difference(INDICATORS) or not isinstance(uncertain, bool):
        raise ValueError("Invalid indicators")
    if flagged:
        return "SUSPICIOUS", "VERIFY_LINK"
    if uncertain:
        return "UNCERTAIN", "INSUFFICIENT_CONTEXT"
    if not signals:
        return "NO_OBVIOUS_SIGNALS", "VERIFY_INDEPENDENTLY"
    advice = "VERIFY_" + next(item for item in INDICATORS if item in signals)
    suspicious = signals.intersection({"OTP", "PASSWORD"}) or len(signals) > 1
    return ("SUSPICIOUS" if suspicious else "UNCERTAIN"), advice


class CheckWorker:
    def __init__(self, db, tenant):
        if not db.autocommit:
            raise ValueError("Autocommit required for independent leases")
        self.db = db
        self.tenant = str(UUID(str(tenant)))

    def query(self, sql, values):
        with self.db.transaction():
            self.db.execute("SET LOCAL statement_timeout='10s'")
            self.db.execute("SET LOCAL lock_timeout='3s'")
            self.db.execute(
                "SELECT set_config('app.tenant_id',%s,true)", (self.tenant,)
            )
            return self.db.execute(sql, values).fetchone()

    def step(self):
        lease = uuid4()
        job = self.query("SELECT * FROM public.scam_claim(%s)", (lease,))
        if job is None:
            return None
        jid, version, codes, uncertain = job
        try:
            label, advice = assess(codes, uncertain)
        except (ValueError, TypeError):
            label = advice = None
        result = self.query(
            "SELECT public.scam_finish(%s,%s,%s,%s,%s)",
            (jid, lease, version, label, advice),
        )[0]
        if result in (
            "STATE_CONFLICT",
            "VERSION_CONFLICT",
            "RESOURCE_EXPIRED",
            "RESOURCE_NOT_FOUND",
        ):
            return "STALE"
        if result != "OK":
            raise RuntimeError("Check result rejected")
        return "READY" if label else "FAILED"

    def expire(self):
        return self.query("SELECT public.scam_expire(%s)", (50,))[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    stop = Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    try:
        tenant = UUID(os.environ["CHECK_TENANT"])
        dsn = os.environ["CHECK_DSN"]
    except (KeyError, ValueError):
        parser.error("Configure CHECK_TENANT and CHECK_DSN")
    while not stop.is_set():
        try:
            with psycopg.connect(dsn, autocommit=True, connect_timeout=5) as db:
                worker = CheckWorker(db, tenant)
                while not stop.is_set():
                    expired = worker.expire()
                    outcome = worker.step()
                    if args.once:
                        print(f"expired={expired} outcome={outcome or 'IDLE'}")
                        return
                    if not outcome and expired < 50:
                        stop.wait(1)
        except (psycopg.Error, RuntimeError):
            if args.once:
                parser.exit(
                    1,
                    "Scam Check failed. Check service identity and database availability.\n",
                )
            print("Scam Check unavailable, retrying", file=sys.stderr, flush=True)
            stop.wait(5)


if __name__ == "__main__":
    main()
