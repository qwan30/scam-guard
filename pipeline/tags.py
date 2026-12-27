"""Tenant-bound sandbox risk tag service commands."""

import argparse
import os
import signal
import time
from datetime import datetime
from decimal import Decimal, InvalidOperation
from threading import Event
from uuid import UUID, uuid4

import psycopg


def execute(args):
    with psycopg.connect(os.environ["TAG_DSN"], connect_timeout=5) as db:
        db.execute("SET LOCAL statement_timeout='30s'")
        db.execute("SET LOCAL lock_timeout='5s'")
        db.execute("SELECT set_config('app.tenant_id',%s,true)", (str(args.tenant),))
        if args.action == "expire":
            count = db.execute(
                "SELECT public.tag_expire(%s)", (args.batch,)
            ).fetchone()[0]
            return f"processed={count}"
        if args.action == "propose":
            result = db.execute(
                "SELECT public.tag_propose(%s,%s,%s,%s,%s,%s)",
                (
                    args.tag,
                    args.report,
                    args.version,
                    args.confidence,
                    args.deadline,
                    uuid4().hex,
                ),
            ).fetchone()[0]
        else:
            result = db.execute(
                "SELECT public.tag_revoke(%s,%s,%s,%s,%s)",
                (args.tag, args.version, args.source_version, args.reason, uuid4().hex),
            ).fetchone()[0]
        if result != "OK":
            raise ValueError("command rejected")
        return "OK"


def confidence(raw):
    try:
        return Decimal(raw)
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError("Invalid confidence") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant", type=UUID, required=True)
    commands = parser.add_subparsers(dest="action", required=True)
    propose = commands.add_parser("propose")
    revoke = commands.add_parser("revoke")
    for command in (propose, revoke):
        command.add_argument("--tag", type=UUID, required=True)
        command.add_argument("--version", type=int, required=True)
    propose.add_argument("--report", type=UUID, required=True)
    propose.add_argument("--confidence", type=confidence, required=True)
    propose.add_argument("--deadline", type=datetime.fromisoformat, required=True)
    revoke.add_argument("--source-version", type=int, required=True)
    revoke.add_argument(
        "--reason", choices=["SOURCE_REVOKED", "SOURCE_CORRECTED"], required=True
    )
    expire = commands.add_parser("expire")
    expire.add_argument("--batch", type=int, default=50)
    expire.add_argument("--interval", type=int)
    args = parser.parse_args()
    if args.action == "propose" and (
        args.deadline.tzinfo is None
        or not args.confidence.is_finite()
        or not 0 <= args.confidence <= 1
    ):
        parser.error(
            "Use a timezone-aware deadline and finite confidence between zero and one"
        )
    interval = getattr(args, "interval", None)
    if interval is not None and not 1 <= interval <= 3600:
        parser.error("Interval must be 1 to 3600 seconds")
    stop = Event()
    if interval:
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stop.set())
    while not stop.is_set():
        try:
            print(execute(args), flush=True)
        except (KeyError, ValueError, psycopg.Error):
            parser.exit(
                1,
                "Tag command failed. Check scoped login, source, version and deadline.\n",
            )
        if not interval:
            break
        end = time.monotonic() + interval
        while (delay := end - time.monotonic()) > 0 and not stop.is_set():
            stop.wait(min(delay, 0.25))


if __name__ == "__main__":
    main()
