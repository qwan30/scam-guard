from dataclasses import replace

import pytest

from pipeline.batch.publish import digest, publish
from pipeline.batch.test_publish import intent, sender, setup_batch, tenant
from pipeline.lineage.index import Index


def test_chain(tmp_path):
    grant = setup_batch(tmp_path)
    snap = publish(tmp_path, tmp_path / "lake", grant)
    release = digest(snap / "manifest.json")
    db = Index(tmp_path / "index.db", tenant)
    db.ingest(snap, grant, release)
    db.ingest(snap, grant, release)
    row = f"row:{release}:{intent}"
    (source,) = db.trace(row, upstream=True)
    assert source.endswith(":1")
    path = [row]
    for kind in ("feature", "snapshot", "decision", "label", "dataset", "model"):
        child = kind + ":demo"
        db.derive(child, [path[-1]])
        path.append(child)
    assert db.trace(source) == path
    assert db.trace(path[-1], upstream=True) == list(reversed([source] + path[:-1]))
    with pytest.raises(OverflowError):
        db.trace(source, limit=2)
    with pytest.raises(ValueError):
        db.derive("feature:demo", ["row:missing"])
    other = Index(tmp_path / "index.db", sender)
    with pytest.raises(ValueError):
        other.trace(row)
    with pytest.raises(ValueError):
        other.ingest(snap, replace(grant, tenant=sender), release)
    db.revoke(source, "correction-1")
    with pytest.raises(ValueError):
        db.require_current("model:demo")
    db = Index(tmp_path / "index.db", tenant)
    for _ in range(20):
        if db.advance(2):
            break
    else:
        pytest.fail("pending after restart")
    for item in path:
        with pytest.raises(ValueError):
            db.require_current(item)
    with pytest.raises(ValueError):
        db.derive("model:second", ["dataset:demo"])
    with pytest.raises(ValueError):
        db.revoke(row, "correction-1")
    (snap / "origin.sqlite").write_bytes(b"bad")
    with pytest.raises(ValueError):
        db.ingest(snap, grant, release)


def test_fanout(tmp_path):
    db = Index(tmp_path / "index.db", tenant)
    db.event("event:a")
    db.event("event:b")
    db.derive("row:a", ["event:a"])
    db.derive("row:b", ["event:b"])
    for n in range(12):
        db.derive(f"feature:{n}", ["row:a"])
    with pytest.raises(ValueError):
        db.derive("feature:1", ["row:b"])
    db.revoke("event:a", "case-1")
    db.revoke("event:a", "case-1")
    assert not db.advance(3)
    with pytest.raises(ValueError):
        db.require_current("row:b")
    for _ in range(50):
        if db.advance(3):
            break
    db.require_current("row:b")
    for n in range(12):
        with pytest.raises(ValueError):
            db.require_current(f"feature:{n}")
