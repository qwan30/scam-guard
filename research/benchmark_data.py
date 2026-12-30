"""Recheck the archived synthetic scale fixture and isolate a signed replay drill."""

from contextlib import closing
from hashlib import sha256
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import pyarrow.parquet as pq

from pipeline.batch.publish import (
    Grant,
    decode,
    digest,
    identifier,
    require,
    schema,
    scope,
    stamp,
)
from pipeline.batch.registry import Approval, Registry
from pipeline.lineage.index import Index
from research.benchmark_audit import audit, checked_rows, verified_bytes

WORLD = Path("build/benchmark-d97643c")
SNAPSHOT = Path(
    "build/benchmark-lake/published/sentinel/a2af2ff2-e191-4220-a2b9-d3a35871d0ea/benchmark1"
)
PINS = Path("wp/WP03/benchmark-fixture.json")


def curated(snapshot, files):
    def order(path):
        return path.parent.name, int(path.stem.split("-")[1])

    for path in sorted((snapshot / "curated").rglob("*.parquet"), key=order):
        raw = verified_bytes(path, files[path.relative_to(snapshot).as_posix()])
        parquet = pq.ParquetFile(io.BytesIO(raw))
        require(
            parquet.schema_arrow == schema.remove(schema.get_field_index("day")),
            "curated schema",
        )
        for batch in parquet.iter_batches(batch_size=4096):
            for row in batch.to_pylist():
                require(
                    path.parent.name == "day=" + row["event_time"].date().isoformat(),
                    "partition",
                )
                yield row


def lineage(snapshot, release):
    meta = decode(verified_bytes(snapshot / "manifest.json", release))
    require(meta["duplicates"] == 0, "expected unique attempts")
    files = meta["artifacts"]
    raw = snapshot / "raw"
    grant = Grant(
        identifier(meta["tenant_id"]), meta["version"], meta["manifest_sha256"]
    )
    require(files["raw/manifest.json"] == grant.manifest_sha256, "source digest")
    source = decode(verified_bytes(raw / "manifest.json", grant.manifest_sha256))
    scope(source, grant)
    fields = (set(schema.names) - {"day", "source_line"}) | {"schema_version"}
    names = ("accounts.jsonl", "transfers.jsonl")
    require(
        set(source) == {"schema_version", "tenant_id", "counts", "sha256"}
        and source["counts"] == {n: meta[n.split(".")[0]] for n in names}
        and all(type(v) is int and v > 0 for v in source["counts"].values())
        and source["sha256"] == {n: files["raw/" + n] for n in names},
        "source manifest",
    )
    users = pq.ParquetFile(
        io.BytesIO(
            verified_bytes(snapshot / "accounts.parquet", files["accounts.parquet"])
        )
    ).read()
    accounts = set()
    with (raw / "accounts.jsonl").open("rb") as stream:
        for row in checked_rows(stream, files["raw/accounts.jsonl"]):
            scope(row, grant)
            require(
                set(row) == {"schema_version", "tenant_id", "account_id"},
                "account schema",
            )
            identifier(row["account_id"])
            require(row["account_id"] not in accounts, "duplicate account")
            accounts.add(row["account_id"])
    require(
        len(accounts) == meta["accounts"]
        and users.to_pydict()
        == {
            "account_id": sorted(accounts),
            "tenant_id": [meta["tenant_id"]] * len(accounts),
        },
        "accounts",
    )
    with TemporaryDirectory() as directory:
        origin = Path(directory) / "origin.sqlite"
        origin.write_bytes(
            verified_bytes(snapshot / "origin.sqlite", files["origin.sqlite"])
        )
        with (
            closing(
                sqlite3.connect(origin.as_uri() + "?mode=ro&immutable=1", uri=True)
            ) as db,
            (raw / "transfers.jsonl").open("rb") as stream,
        ):
            db.execute("PRAGMA trusted_schema=OFF")
            origins = db.execute(
                "SELECT intent,fingerprint,source_line FROM origin ORDER BY source_line"
            )
            transfers = checked_rows(stream, files["raw/transfers.jsonl"])
            count = 0
            for count, (tx, (intent, fingerprint, line), row) in enumerate(
                zip(transfers, origins, curated(snapshot, files), strict=True), 1
            ):
                require(
                    type(line) is int
                    and line == count
                    and tx["intent_id"] == intent
                    and sha256(json.dumps(tx, sort_keys=True).encode()).digest()
                    == fingerprint,
                    "origin",
                )
                scope(tx, grant)
                require(set(tx) == fields, "transfer fields")
                identifier(tx["intent_id"])
                identifier(tx["device_id"])
                if tx["evidence_id"] is not None:
                    identifier(tx["evidence_id"])
                require(
                    tx["sender_id"] in accounts
                    and tx["recipient_id"] in accounts
                    and tx["sender_id"] != tx["recipient_id"],
                    "references",
                )
                require(
                    type(tx["amount_vnd"]) is int and tx["amount_vnd"] > 0,
                    "transfer schema",
                )
                del tx["schema_version"]
                tx.update(
                    source_line=line,
                    event_time=stamp(tx["event_time"]),
                    available_at=stamp(tx["available_at"]),
                )
                require(
                    tx == row and tx["available_at"] >= tx["event_time"],
                    "curated mismatch",
                )
            require(count == meta["transfers"] and count > 0, "rows")
            return count


def denied(fn, code):
    try:
        fn()
    except ValueError as exc:
        require(str(exc) == code, "unexpected denial")
        return
    raise AssertionError("missing denial")


def replay(folder):
    actor = "synthetic-replay"
    output = folder / "world"
    subprocess.run(
        [
            sys.executable,
            "simulator/sentinel-pay-sim/generate.py",
            "--output",
            output,
            "--seed",
            "42",
        ],
        check=True,
    )
    root = output / "runtime"
    manifest = root / "manifest.json"
    meta = decode(manifest.read_bytes())
    tenant = meta["tenant_id"]
    key = Ed25519PrivateKey.generate()
    vault = Registry(folder / "registry", {tenant: key.public_key()})
    ticket = Approval(
        Grant(tenant, "dq1", digest(manifest)),
        actor,
        int(time()) + 1800,
        20000,
        1000,
        0,
        30000,
        820000,
    )
    signature = key.sign(ticket.message())
    account = root / "accounts.jsonl"
    original = account.read_bytes()
    account.write_bytes(b"invalid")
    denied(lambda: vault.stage(root, ticket, signature, actor), "checksum")
    queue = list(vault.root.rglob("quarantine/*.json"))
    require(
        len(queue) == 1
        and decode(queue[0].read_bytes())
        == {"owner": "Data Engineering", "reason": "checksum"},
        "quarantine",
    )
    account.write_bytes(original)
    h = vault.stage(root, ticket, signature, actor)
    denied(lambda: vault.resolve(ticket, actor), "unreleased")
    vault.release(ticket, key.sign(ticket.message(h)), actor)
    denied(lambda: vault.ingest(ticket, "other"), "operator")
    for _ in range(2):
        require(vault.ingest(ticket, actor) == h, "release")
    index = Index(vault.path, tenant)
    with index.transaction() as db:
        require(
            db.execute(
                "SELECT count(*) FROM edges WHERE tenant=?", (tenant,)
            ).fetchone()
            == (40000,),
            "edge count",
        )
    with (root / "transfers.jsonl").open("rb") as stream:
        first = decode(next(stream))
        second = decode(next(stream))
    source = "source:" + meta["sha256"]["transfers.jsonl"] + ":1"
    row = "row:" + h + ":" + first["intent_id"]
    require(
        set(index.trace(row, upstream=True)) == {source, "release:" + ticket.ticket},
        "parents",
    )
    child = "feature:" + h + ":amount"
    index.derive(child, [row])
    require(index.trace(source) == [row, child], "trace")
    index.require_current(child)
    index.revoke(source, "synthetic-correction")
    denied(lambda: index.require_current(child), "unavailable or inconsistent lineage")
    index = Index(vault.path, tenant)
    for _ in range(4):
        if index.advance(1):
            break
    else:
        raise AssertionError("pending correction")
    denied(lambda: index.require_current(child), "unavailable or inconsistent lineage")
    denied(lambda: index.require_current(row), "unavailable or inconsistent lineage")
    with index.transaction() as db:
        require(index.status(db, source) == (1,), "source still active")
        corrected = sum(index.status(db, ref) == (1,) for ref in (row, child))
        require(corrected == 2, "incomplete correction")
        other = "row:" + h + ":" + second["intent_id"]
        require(index.status(db, other) == (0,), "unrelated revocation")
        require(
            index.status(db, "release:" + ticket.ticket) == (0,), "premature withdrawal"
        )
    index.require_current(other)
    vault.revoke(ticket, key.sign(ticket.message("revoke")))
    denied(lambda: vault.resolve(ticket, actor), "revoked")
    denied(lambda: index.require_current(other), "unavailable or inconsistent lineage")
    with index.transaction(allow_pending=True) as db:
        require(
            index.status(db, "release:" + ticket.ticket) == (1,) and index.busy(db),
            "withdrawal barrier",
        )
    index = Index(vault.path, tenant)
    for _ in range(20010):
        if index.advance(4096):
            break
    else:
        raise AssertionError("pending withdrawal")
    with index.transaction() as db:
        revoked = db.execute(
            "SELECT COUNT(*) FROM nodes WHERE tenant=? AND ref LIKE 'row:%' AND revoked=1",
            (tenant,),
        ).fetchone()[0]
        require(
            revoked == 20000 and index.status(db, other) == (1,),
            "incomplete withdrawal",
        )
    require(
        vault.history(ticket) == ["checksum", "staged", "released", "revoked"],
        "registry history",
    )
    return dict(
        rows=20000,
        release_sha256=h,
        events=vault.history(ticket),
        revoked_rows=revoked,
        ingestions=2,
        edges_before_correction=40000,
        corrected_descendants=corrected,
    )


def run():
    expected = decode(PINS.read_bytes())
    if not all(p.is_dir() for p in (WORLD, SNAPSHOT)):
        raise SystemExit(
            "BLOCKED missing archived synthetic inputs. See wp/WP03/progress.md"
        )
    result = audit(
        WORLD, expected["world_sha256"], SNAPSHOT, expected["publication_sha256"]
    )
    require(result == expected, "scale audit")
    links = lineage(SNAPSHOT, expected["publication_sha256"])
    with TemporaryDirectory() as folder:
        drill = replay(Path(folder))
    return dict(
        archived_fixture=result,
        verified_transfer_links=links,
        synthetic_replay=drill,
        scale_maturity="BLOCKED"
        if not all(result["eligible_before_next_split"].values())
        else "AVAILABLE",
    )


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
