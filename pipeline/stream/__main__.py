import argparse
import json
import os
from pathlib import Path
import time
from uuid import UUID

import psycopg

from .runtime import (
    TOPICS,
    allowed,
    consume,
    publisher,
    reader,
    relay,
    repair,
    redeliver,
    redrive,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode",
        choices=["install", "relay", "consume", "repair", "redeliver", "redrive"],
    )
    parser.add_argument("--scope", default="live")
    parser.add_argument("--topic", action="append", choices=TOPICS)
    parser.add_argument("--approval", type=UUID)
    args = parser.parse_args()
    if (args.mode == "redrive") != bool(args.approval):
        parser.error("--approval is required exclusively for redrive")
    if args.mode == "redrive" and (args.topic or args.scope != "live"):
        parser.error("redrive requires live scope and does not accept --topic")
    if args.mode == "redeliver" and (args.topic or args.scope != "live"):
        parser.error("redeliver requires live scope and does not accept --topic")
    with psycopg.connect(os.environ["STREAM_DSN"], autocommit=True) as db:
        if args.mode == "install":
            with db.transaction():
                for file in ("install.sql", "security.sql"):
                    db.execute(Path(__file__).with_name(file).read_text())
            return
        scope = args.scope
        if "STREAM_TENANT" in os.environ:
            db.execute(
                "SELECT set_config('app.tenant_id',%s,false)",
                (os.environ["STREAM_TENANT"],),
            )
        allowed(db, scope)
        if args.mode == "repair":
            repair(db, scope)
            return
        broker = json.loads(os.getenv("STREAM_KAFKA_AUTH", "{}")) | {
            "bootstrap.servers": os.environ["STREAM_KAFKA"]
        }
        if args.mode == "redrive":
            print(
                json.dumps(
                    {"acknowledged": redrive(db, publisher(broker), args.approval)}
                )
            )
            return
        if args.mode == "redeliver":
            print(json.dumps({"acknowledged": redeliver(db, publisher(broker))}))
            return
        if args.mode == "relay":
            p = publisher(broker)
            while True:
                sent = relay(db, p, scope)
                if scope != "live":
                    return
                if not sent:
                    time.sleep(0.25)
        topics = args.topic or [
            t for t, meta in TOPICS.items() if "projection" in meta["consumers"]
        ]
        c = reader(broker, topics, scope)
        try:
            deadline = time.monotonic()
            while True:
                consume(db, c, scope, timeout=1)
                if time.monotonic() >= deadline:
                    repair(db, scope)
                    deadline = time.monotonic() + 5
        finally:
            c.close()


if __name__ == "__main__":
    main()
