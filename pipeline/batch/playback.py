"""Paced SentinelPaySim playback into an isolated synthetic lab pipe."""

import argparse
import hashlib
import json
import sqlite3
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

from pipeline.batch.publish import Grant, decode, digest, publish, require, stamp


def playback(runtime, pin, rate, sink, *, clock=time.monotonic_ns, sleep=time.sleep):
    require(type(rate) is int and 1 <= rate <= 1000000, "rate")
    raw = (runtime / "manifest.json").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == pin, "manifest")
    manifest = decode(raw)
    grant = Grant(manifest["tenant_id"], "playback", pin)
    with (
        tempfile.TemporaryDirectory() as folder,
        closing(sqlite3.connect(Path(folder) / "queue.db")) as db,
    ):
        snapshot = publish(runtime, Path(folder) / "validated", grant)
        db.execute(
            "CREATE TABLE queue(available TEXT, line INTEGER, body BLOB, PRIMARY KEY(available,line)) WITHOUT ROWID"
        )
        with (snapshot / "raw" / "transfers.jsonl").open("rb") as src:
            for line, body in enumerate(src, 1):
                available = stamp(decode(body)["available_at"]).isoformat(
                    timespec="microseconds"
                )
                require(body.endswith(b"\n"), "framing")
                db.execute("INSERT INTO queue VALUES(?,?,?)", (available, line, body))
        db.commit()
        require(
            digest(snapshot / "raw" / "transfers.jsonl")
            == manifest["sha256"]["transfers.jsonl"],
            "checksum",
        )
        result = hashlib.sha256()
        start = clock()
        count = 0
        for (body,) in db.execute("SELECT body FROM queue ORDER BY available,line"):
            due = start + count * 1000000000 // rate
            while (delay := due - clock()) > 0:
                sleep(delay / 1000000000)
            require(sink.write(body) == len(body), "short_write")
            sink.flush()
            result.update(body)
            count += 1
        return dict(
            events=count,
            sha256=result.hexdigest(),
            elapsed_ns=clock() - start,
            rate=rate,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("runtime", type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument(
        "--rate", type=int, required=True, help="Target attempts per second"
    )
    args = parser.parse_args()
    report = playback(args.runtime, args.manifest_sha256, args.rate, sys.stdout.buffer)
    print(json.dumps(report), file=sys.stderr)
