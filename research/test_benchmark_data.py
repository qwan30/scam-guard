import json
from hashlib import sha256
import sqlite3

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from pipeline.batch.publish import Grant, Rejected, digest, publish
from pipeline.batch.test_publish import setup_batch, tenant
from research import benchmark_data as suite


@pytest.fixture
def snapshot(tmp_path):
    setup_batch(tmp_path)
    raw = tmp_path / "transfers.jsonl"
    raw.write_bytes(raw.read_bytes().splitlines(keepends=True)[0])
    path = tmp_path / "manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest["counts"][raw.name] = 1
    manifest["sha256"][raw.name] = digest(raw)
    path.write_bytes(json.dumps(manifest).encode())
    return publish(tmp_path, tmp_path / "lake", Grant(tenant, "dq1", digest(path)))


def test_lineage(snapshot):
    assert suite.lineage(snapshot, digest(snapshot / "manifest.json")) == 1


@pytest.mark.parametrize("mode", ["fingerprint", "origin", "transfer", "accounts"])
def test_rehashed_lineage_discrepancy(snapshot, mode):
    if mode in {"fingerprint", "origin"}:
        file = snapshot / "origin.sqlite"
        db = sqlite3.connect(file)
        try:
            with db:
                if mode == "fingerprint":
                    db.execute("UPDATE origin SET fingerprint=x'01'")
                else:
                    db.execute("UPDATE origin SET source_line=2")
        finally:
            db.close()
    else:
        file = (
            snapshot / "accounts.parquet"
            if mode == "accounts"
            else next((snapshot / "curated").rglob("*.parquet"))
        )
        table = pq.ParquetFile(file).read()
        col = "account_id" if mode == "accounts" else "amount_vnd"
        table = table.set_column(
            table.schema.get_field_index(col),
            col,
            pa.array(["wrong"] * len(table) if mode == "accounts" else [1]),
        )
        pq.write_table(table, file)
    path = snapshot / "manifest.json"
    report = json.loads(path.read_bytes())
    with pytest.raises(Rejected, match="pins"):
        suite.lineage(snapshot, digest(path))
    report["artifacts"][file.relative_to(snapshot).as_posix()] = digest(file)
    path.write_bytes(json.dumps(report).encode())
    with pytest.raises(Rejected, match="origin|curated mismatch|accounts"):
        suite.lineage(snapshot, digest(path))


def test_missing_archive_is_blocked(monkeypatch, tmp_path):
    monkeypatch.setattr(suite, "WORLD", tmp_path / "absent")
    with pytest.raises(SystemExit, match="BLOCKED"):
        suite.run()


def test_success_required_for_denial_probes():
    with pytest.raises(AssertionError):
        suite.denied(lambda: None, "operator")
    with pytest.raises(Rejected, match="unexpected denial"):
        suite.denied(lambda: int("wrong"), "operator")


@pytest.mark.parametrize("defect", ["account", "transfer", "counts", "digest"])
def test_source_contract(snapshot, defect):
    path = snapshot / "manifest.json"
    report = json.loads(path.read_bytes())
    manifest = snapshot / "raw/manifest.json"
    source = json.loads(manifest.read_bytes())
    if defect in {"account", "transfer"}:
        data = snapshot / "raw" / (defect + "s.jsonl")
        records = list(map(json.loads, data.read_bytes().splitlines()))
        if defect == "account":
            records[0]["schema_version"] = True
        else:
            records[0]["source_line"] = 1234
            origin = snapshot / "origin.sqlite"
            fingerprint = sha256(
                json.dumps(records[0], sort_keys=True).encode()
            ).digest()
            db = sqlite3.connect(origin)
            try:
                with db:
                    db.execute("UPDATE origin SET fingerprint=?", (fingerprint,))
            finally:
                db.close()
            report["artifacts"]["origin.sqlite"] = digest(origin)
        data.write_bytes(b"".join(json.dumps(r).encode() + b"\n" for r in records))
        report["artifacts"]["raw/" + data.name] = source["sha256"][data.name] = digest(
            data
        )
    elif defect == "counts":
        source["counts"]["accounts.jsonl"] += 1
    else:
        source["sha256"]["transfers.jsonl"] = "0" * 64
    manifest.write_bytes(json.dumps(source).encode())
    report["manifest_sha256"] = report["artifacts"]["raw/manifest.json"] = digest(
        manifest
    )
    path.write_bytes(json.dumps(report).encode())
    with pytest.raises(Rejected):
        suite.lineage(snapshot, digest(path))


def test_stuck_correction_must_fail(monkeypatch, tmp_path):
    monkeypatch.setattr(suite.Index, "advance", lambda self, limit: True)
    with pytest.raises(ValueError, match="unavailable or inconsistent lineage"):
        suite.replay(tmp_path)
