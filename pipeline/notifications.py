"""Dispatch durable in-app deliveries once or on a fixed delay."""

import argparse
import os
import signal
import time
from threading import Event
from uuid import UUID

import psycopg


def dispatch(
    dsn: str, tenant: UUID, batch: int, *, expire_requests: bool = False
) -> int:
    if not 1 <= batch <= 100:
        raise ValueError("Batch must be between 1 and 100")
    with psycopg.connect(dsn, connect_timeout=5) as db:
        db.execute("SET LOCAL statement_timeout = '30s'")
        db.execute("SET LOCAL lock_timeout = '5s'")
        db.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant),))
        if expire_requests:
            return db.execute(
                "SELECT public.evidence_request_expire(%s)", (batch,)
            ).fetchone()[0]
        return db.execute(
            "SELECT public.notification_dispatch(%s)", (batch,)
        ).fetchone()[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant", type=UUID, required=True)
    parser.add_argument("--batch", type=int, default=100)
    parser.add_argument(
        "--interval", type=int, help="seconds between batches (1 to 3600)"
    )
    parser.add_argument(
        "--cycles", type=int, help="stop after this many scheduled batches"
    )
    parser.add_argument(
        "--expire-requests",
        action="store_true",
        help="expire unanswered evidence requests with REQUEST_DSN",
    )
    args = parser.parse_args()
    if args.interval is not None and not 1 <= args.interval <= 3600:
        parser.error("interval must be between 1 and 3600 seconds")
    if args.cycles is not None and (args.cycles < 1 or args.interval is None):
        parser.error("cycles requires an interval and a positive count")
    stop = Event()
    if args.interval:
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stop.set())
    remaining = args.cycles
    while not stop.is_set():
        try:
            processed = dispatch(
                os.environ[
                    "REQUEST_DSN" if args.expire_requests else "NOTIFICATION_DSN"
                ],
                args.tenant,
                args.batch,
                expire_requests=args.expire_requests,
            )
        except (KeyError, ValueError, psycopg.Error):
            parser.exit(
                1,
                "Worker failed. Check worker credentials, tenant and batch.\n",
            )
        print(f"processed={processed}", flush=True)
        if remaining is not None:
            remaining -= 1
        if not args.interval or remaining == 0:
            break
        deadline = time.monotonic() + args.interval
        while (delay := deadline - time.monotonic()) > 0:
            if stop.wait(min(delay, 0.25)):
                break


if __name__ == "__main__":
    main()
