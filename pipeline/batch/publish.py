"""Publish an approved SentinelPaySim runtime export to a private local lake."""

import hashlib
import json
import re
import shutil
import sqlite3
import tempfile
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import UUID, uuid4

import pyarrow as pa
import pyarrow.parquet as pq


@dataclass(frozen=True)
class Grant:
    tenant: str
    version: str
    manifest_sha256: str


class Rejected(ValueError):
    pass


def require(ok, reason):
    if not ok:
        raise Rejected(reason)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate_field")
    return result


def decode(raw):
    obj = json.loads(raw, object_pairs_hook=unique)
    require(type(obj) is dict, "object")
    return obj


def identifier(value):
    require(
        type(value) is str and str(UUID(value)) == value and UUID(value).int,
        "identifier",
    )
    return value


def stamp(value):
    require(
        type(value) is str
        and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z", value),
        "utc",
    )
    return datetime.fromisoformat(value)


def scope(row, grant):
    require(
        type(row.get("schema_version")) is int and row["schema_version"] == 1, "schema"
    )
    require(row.get("tenant_id") == grant.tenant, "scope")


def records(raw, name, manifest, grant):
    key = name + ".jsonl"
    count = manifest["counts"][key]
    require(type(count) is int and count > 0, "count")
    with (raw / key).open("rb") as source:
        for number, line in enumerate(source, 1):
            require(number <= count, "count")
            row = decode(line)
            scope(row, grant)
            yield number, row
        require(source.tell() > 0 and number == count, "count")


schema = pa.schema(
    [
        (name, pa.string())
        for name in (
            "tenant_id",
            "intent_id",
            "sender_id",
            "recipient_id",
            "device_id",
            "evidence_id",
        )
    ]
    + [
        ("amount_vnd", pa.int64()),
        ("event_time", pa.timestamp("us", "UTC")),
        ("available_at", pa.timestamp("us", "UTC")),
        ("day", pa.string()),
        ("source_line", pa.int64()),
    ]
)


def normalize(stage, manifest, grant, db):
    raw = stage / "raw"
    accounts = set()
    for _, row in records(raw, "accounts", manifest, grant):
        require(
            set(row) == {"schema_version", "tenant_id", "account_id"}, "account_fields"
        )
        account = identifier(row["account_id"])
        require(account not in accounts, "duplicate_account")
        accounts.add(account)
    pq.write_table(
        pa.table(
            {
                "account_id": sorted(accounts),
                "tenant_id": [grant.tenant] * len(accounts),
            }
        ),
        stage / "accounts.parquet",
    )
    db.execute(
        "CREATE TABLE origin(intent TEXT PRIMARY KEY, fingerprint BLOB NOT NULL, source_line INTEGER NOT NULL) WITHOUT ROWID"
    )
    stats = {
        "accounts": len(accounts),
        "duplicates": 0,
        "late": 0,
        "transfers": 0,
        "missing_evidence": 0,
    }
    batch = []
    fields = (set(schema.names) - {"day", "source_line"}) | {"schema_version"}

    def flush():
        pq.write_to_dataset(
            pa.Table.from_pylist(batch, schema=schema),
            root_path=str(stage / "curated"),
            partition_cols=["day"],
            basename_template=f"part-{stats['transfers']}-{{i}}.parquet",
            use_threads=False,
        )
        batch.clear()

    for number, row in records(raw, "transfers", manifest, grant):
        require(set(row) == fields, "transfer_fields")
        for key in ("intent_id", "device_id", "sender_id", "recipient_id"):
            identifier(row[key])
        if row["evidence_id"] is not None:
            identifier(row["evidence_id"])
        sender, receiver = row["sender_id"], row["recipient_id"]
        require(
            sender in accounts and receiver in accounts and sender != receiver,
            "account_reference",
        )
        require(
            type(row["amount_vnd"]) is int and 0 < row["amount_vnd"] < 2**63, "amount"
        )
        event = stamp(row["event_time"])
        available = stamp(row["available_at"])
        require(available >= event, "availability")
        signature = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).digest()
        intent = row["intent_id"]
        if not db.execute(
            "INSERT OR IGNORE INTO origin VALUES(?,?,?)", (intent, signature, number)
        ).rowcount:
            require(
                db.execute(
                    "SELECT fingerprint FROM origin WHERE intent=?", (intent,)
                ).fetchone()[0]
                == signature,
                "conflicting_duplicate",
            )
            stats["duplicates"] += 1
            continue
        stats["late"] += available > event
        stats["missing_evidence"] += row["evidence_id"] is None
        stats["transfers"] += 1
        row.update(
            day=event.date().isoformat(),
            event_time=event,
            available_at=available,
            source_line=number,
        )
        batch.append(row)
        if len(batch) == 32768:
            flush()
    if batch:
        flush()
    db.commit()
    return stats


def publish(source: Path, lake: Path, grant: Grant):
    lake.mkdir(parents=True, exist_ok=True)
    try:
        identifier(grant.tenant)
        require(re.fullmatch("[a-z0-9][a-z0-9_-]{0,47}", grant.version), "version")
        require(re.fullmatch("[a-f0-9]{64}", grant.manifest_sha256), "approval")
        target = lake / "published" / "sentinel" / grant.tenant / grant.version
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=lake) as work:
            stage = Path(work) / "snapshot"
            raw = stage / "raw"
            raw.mkdir(parents=True)
            meta = (source / "manifest.json").read_bytes()
            require(
                hashlib.sha256(meta).hexdigest() == grant.manifest_sha256, "approval"
            )
            manifest = decode(meta)
            scope(manifest, grant)
            (raw / "manifest.json").write_bytes(meta)
            for key in ("accounts.jsonl", "transfers.jsonl"):
                shutil.copyfile(source / key, raw / key)
                require(digest(raw / key) == manifest["sha256"][key], "checksum")
            with closing(sqlite3.connect(stage / "origin.sqlite")) as db:
                report = normalize(stage, manifest, grant, db)
            report.update(
                source="SentinelPaySim",
                version=grant.version,
                tenant_id=grant.tenant,
                manifest_sha256=grant.manifest_sha256,
                artifacts={
                    p.relative_to(stage).as_posix(): digest(p)
                    for p in stage.rglob("*")
                    if p.is_file()
                },
            )
            (stage / "manifest.json").write_text(json.dumps(report, sort_keys=True))
            if not target.exists():
                try:
                    stage.rename(target)
                except OSError:
                    if not target.exists():
                        raise
            entries = list(target.rglob("*"))
            require(
                not any(p.is_symlink() or p.is_junction() for p in entries),
                "corrupt_snapshot",
            )
            inventory = {
                p.relative_to(target).as_posix() for p in entries if p.is_file()
            }
            existing = decode((target / "manifest.json").read_bytes())
            require(
                existing["manifest_sha256"] == grant.manifest_sha256, "version_conflict"
            )
            require(existing == report, "corrupt_snapshot")
            require(
                inventory == set(existing["artifacts"]) | {"manifest.json"},
                "corrupt_snapshot",
            )
            require(
                all(
                    digest(target / name) == expected
                    for name, expected in existing["artifacts"].items()
                ),
                "corrupt_snapshot",
            )
            return target
    except (ValueError, KeyError, TypeError, FileNotFoundError, OverflowError) as exc:
        code = str(exc) if isinstance(exc, Rejected) else "invalid_batch"
        queue = lake / "quarantine"
        queue.mkdir(exist_ok=True)
        (queue / f"{uuid4()}.json").write_text(
            json.dumps({"owner": "Data Engineering", "reason": code})
        )
        raise Rejected(code) from None
