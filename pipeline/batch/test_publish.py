import hashlib
import json
from uuid import UUID

import pyarrow.parquet as pq
import pytest

from pipeline.batch.publish import Grant, Rejected, publish

tenant, sender, receiver, intent, device = [str(UUID(int=i)) for i in range(1, 6)]


def setup_batch(root, **changes):
    stamp = "2026-01-01T00:00:00Z"
    common = {"schema_version": 1, "tenant_id": tenant}
    accounts = [dict(common, account_id=x) for x in (sender, receiver)]
    tx = dict(
        common,
        intent_id=intent,
        sender_id=sender,
        recipient_id=receiver,
        amount_vnd=5000,
        event_time=stamp,
        available_at=stamp,
        device_id=device,
        evidence_id=None,
    )
    tx.update(changes)
    manifest = dict(common, sha256={}, counts={})
    for name, rows in [("accounts.jsonl", accounts), ("transfers.jsonl", [tx, tx])]:
        data = "".join(json.dumps(row) + "\n" for row in rows).encode()
        (root / name).write_bytes(data)
        manifest["sha256"][name] = hashlib.sha256(data).hexdigest()
        manifest["counts"][name] = len(rows)
    raw = json.dumps(manifest).encode()
    (root / "manifest.json").write_bytes(raw)
    return Grant(tenant, "dev1", hashlib.sha256(raw).hexdigest())


def test_publish(tmp_path):
    grant = setup_batch(tmp_path)
    dest = tmp_path / "lake"
    path = publish(tmp_path, dest, grant)
    assert path == publish(tmp_path, dest, grant)
    assert json.loads((path / "manifest.json").read_text())["duplicates"] == 1
    assert pq.read_table(path / "curated").column("amount_vnd").to_pylist() == [5000]
    with pytest.raises(Rejected):
        publish(tmp_path, dest, setup_batch(tmp_path, amount_vnd=100))
    assert pq.read_table(path / "curated").num_rows == 1


@pytest.mark.parametrize(
    "change",
    [
        {"amount_vnd": True},
        {"sender_id": device},
        {"available_at": "2025-01-01T00:00:00Z"},
        {"oracle": True},
        {"schema_version": 2},
    ],
)
def test_invalid(tmp_path, change):
    grant = setup_batch(tmp_path, **change)
    dest = tmp_path / "lake"
    with pytest.raises(Rejected):
        publish(tmp_path, dest, grant)
    assert not list(dest.glob("published/**/manifest.json"))
    (notice,) = (dest / "quarantine").glob("*.json")
    assert sender not in notice.read_text()
    assert json.loads(notice.read_text())["owner"] == "Data Engineering"


def test_corruption(tmp_path):
    grant = setup_batch(tmp_path)
    (tmp_path / "transfers.jsonl").write_text("")
    with pytest.raises(Rejected, match="checksum"):
        publish(tmp_path, tmp_path / "lake", grant)


def test_interrupted_writer(tmp_path, monkeypatch):
    grant = setup_batch(tmp_path)
    dest = tmp_path / "lake"

    def fail(*args, **kwargs):
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(pq, "write_to_dataset", fail)
        with pytest.raises(OSError):
            publish(tmp_path, dest, grant)
    assert not list(dest.rglob("manifest.json"))
    assert publish(tmp_path, dest, grant).is_dir()


def test_untracked_partition(tmp_path):
    grant = setup_batch(tmp_path)
    dest = tmp_path / "lake"
    path = publish(tmp_path, dest, grant)
    (path / "curated" / "extra.parquet").write_bytes(b"junk")
    with pytest.raises(Rejected, match="corrupt_snapshot"):
        publish(tmp_path, dest, grant)


def test_forged_report(tmp_path):
    grant = setup_batch(tmp_path)
    dest = tmp_path / "lake"
    path = publish(tmp_path, dest, grant)
    file = path / "manifest.json"
    report = json.loads(file.read_bytes())
    report.update(transfers=900, version="wrong")
    file.write_text(json.dumps(report))
    with pytest.raises(Rejected, match="corrupt_snapshot"):
        publish(tmp_path, dest, grant)
