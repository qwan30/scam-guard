import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from dataclasses import replace
from time import time

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from pipeline.batch.publish import Rejected
from pipeline.batch.registry import Approval, Registry
from pipeline.batch.test_publish import setup_batch, tenant, intent
from pipeline.lineage.index import Index


@pytest.fixture
def world(tmp_path):
    grant = setup_batch(tmp_path)
    key = Ed25519PrivateKey.generate()
    registry = Registry(tmp_path / "vault", {tenant: key.public_key()})
    approval = Approval(grant, "loader", int(time()) + 600, 1, 2, 500000, 0, 1000000)
    return registry, approval, key


def test_owner_signoff(tmp_path, world):
    registry, a, key = world
    signature = key.sign(a.message())
    report = registry.stage(tmp_path, a, signature, "loader")
    with pytest.raises(Rejected):
        registry.resolve(a, "loader")
    with pytest.raises(Rejected):
        registry.release(a, signature, "loader")
    approval = key.sign(a.message(report))
    registry.release(a, approval, "loader")
    registry.release(a, approval, "loader")
    path, h = registry.resolve(a, "loader")
    assert h == report and path.is_dir()
    with pytest.raises(Rejected):
        registry.resolve(a, "other")
    registry.revoke(a, key.sign(a.message("revoke")))
    with pytest.raises(Rejected):
        registry.resolve(a, "loader")
    with pytest.raises(Rejected):
        registry.release(a, approval, "loader")
    assert registry.history(a).count("released") == 1


def test_denied(tmp_path, world):
    registry, a, key = world
    for bad in (
        replace(a, source="external"),
        replace(a, purpose="training"),
        replace(a, expires=1),
    ):
        with pytest.raises(Rejected):
            registry.stage(tmp_path, bad, key.sign(bad.message()), "loader")
    with pytest.raises(Rejected):
        registry.stage(tmp_path, a, key.sign(a.message()), "other")
    with pytest.raises(Rejected):
        registry.stage(
            tmp_path, a, Ed25519PrivateKey.generate().sign(a.message()), "loader"
        )
    assert not (tmp_path / "vault" / "private").exists()


def test_drift(tmp_path, world):
    registry, a, key = world
    a = replace(a, max_duplicate_ppm=0)
    with pytest.raises(Rejected, match="distribution"):
        registry.stage(tmp_path, a, key.sign(a.message()), "loader")
    assert "distribution" in registry.history(a)
    with pytest.raises(Rejected):
        registry.resolve(a, "loader")


def test_replay_after_quarantine(tmp_path, world):
    registry, a, key = world
    file = tmp_path / "accounts.jsonl"
    raw = file.read_bytes()
    file.write_bytes(b"broken")
    with pytest.raises(Rejected):
        registry.stage(tmp_path, a, key.sign(a.message()), "loader")
    file.write_bytes(raw)
    h = registry.stage(tmp_path, a, key.sign(a.message()), "loader")
    registry.release(a, key.sign(a.message(h)), "loader")
    assert registry.history(a) == ["checksum", "staged", "released"]
    path, _ = registry.resolve(a, "loader")
    (path / "manifest.json").write_text(json.dumps({}))
    with pytest.raises(Rejected):
        registry.resolve(a, "loader")


def test_withdrawal_must_target_current_ticket(tmp_path, world):
    registry, approval, key = world
    manifest = registry.stage(
        tmp_path, approval, key.sign(approval.message()), "loader"
    )
    registry.release(approval, key.sign(approval.message(manifest)), "loader")
    alternate = replace(approval, operator="replacement")
    with pytest.raises(Rejected, match="version_conflict"):
        registry.revoke(alternate, key.sign(alternate.message("revoke")))
    assert registry.history(approval) == ["staged", "released"]
    assert registry.resolve(approval, "loader")[1] == manifest
    registry.revoke(approval, key.sign(approval.message("revoke")))
    assert registry.history(approval) == ["staged", "released", "revoked"]


def test_registry_lineage_atomic_withdrawal(tmp_path, world):
    registry, a, key = world
    h = registry.stage(tmp_path, a, key.sign(a.message()), "loader")
    index = Index(registry.path, tenant)
    with pytest.raises(Rejected):
        registry.ingest(a, "loader")
    registry.release(a, key.sign(a.message(h)), "loader")
    with pytest.raises(Rejected):
        registry.ingest(a, "wrong")
    snapshot, _ = registry.resolve(a, "loader")
    with pytest.raises(ValueError):
        index.ingest(snapshot, a.grant, h)
    for _ in range(2):
        assert registry.ingest(a, "loader") == h
    row = f"row:{h}:{intent}"
    root = "release:" + a.ticket
    assert root in index.trace(row, upstream=True)
    index.derive("feature:test", [row])
    index.derive("dataset:test", ["feature:test"])
    index.derive("model:test", ["dataset:test"])
    index.event("event:unrelated")
    signature = key.sign(a.message("revoke"))
    with registry.transaction() as db:
        db.execute(
            "CREATE TRIGGER fail BEFORE INSERT ON pending BEGIN SELECT RAISE(ABORT,'interrupt'); END"
        )
    with pytest.raises(sqlite3.IntegrityError):
        registry.revoke(a, signature)
    index.require_current("model:test")
    assert registry.history(a) == ["staged", "released"]
    assert registry.resolve(a, "loader")[1] == h
    with registry.transaction() as db:
        db.execute("DROP TRIGGER fail")
    registry.revoke(a, signature)
    registry.revoke(a, signature)
    with pytest.raises(ValueError):
        index.require_current("model:test")
    assert not index.advance(1)
    resumed = Index(registry.path, tenant)
    for _ in range(10):
        if resumed.advance(1):
            break
    resumed.require_current("event:unrelated")
    for ref in [root, row, "feature:test", "dataset:test", "model:test"]:
        with pytest.raises(ValueError):
            resumed.require_current(ref)
    with pytest.raises(Rejected, match="revoked"):
        registry.ingest(a, "loader")
    assert registry.history(a) == ["staged", "released", "revoked"]


def test_ingest_withdrawal_race(tmp_path, world):
    registry, a, key = world
    h = registry.stage(tmp_path, a, key.sign(a.message()), "loader")
    registry.release(a, key.sign(a.message(h)), "loader")
    start = Barrier(2, timeout=5)

    def ingest():
        start.wait()
        try:
            return registry.ingest(a, "loader")
        except Rejected as error:
            assert str(error) == "revoked"
            return None

    with ThreadPoolExecutor(max_workers=1) as pool:
        task = pool.submit(ingest)
        start.wait()
        registry.revoke(a, key.sign(a.message("revoke")))
        result = task.result()
    index = Index(registry.path, tenant)
    row = f"row:{h}:{intent}"
    with pytest.raises(ValueError):
        index.require_current(row)
    for _ in range(4):
        if index.advance(1):
            break
    with index.transaction() as db:
        assert index.status(db, row) == ((1,) if result == h else None)
    assert registry.history(a) == ["staged", "released", "revoked"]


def test_stale_snapshot_never_becomes_current(tmp_path, world):
    registry, a, key = world
    h = registry.stage(tmp_path, a, key.sign(a.message()), "loader")
    registry.release(a, key.sign(a.message(h)), "loader")
    snapshot, _ = registry.resolve(a, "loader")
    index = Index(registry.path, tenant)
    for release in (None, "release:wrong", "event:" + a.ticket):
        with pytest.raises(ValueError), index.transaction(write=True) as db:
            index.load_origin(db, snapshot, a.grant, h, release=release)
    registry.revoke(a, key.sign(a.message("revoke")))
    for release in (None, "release:" + a.ticket):
        with pytest.raises(ValueError), index.transaction(write=True) as db:
            index.load_origin(db, snapshot, a.grant, h, release=release)
    with pytest.raises(ValueError):
        index.require_current(f"row:{h}:{intent}")

    index.event("event:manual")
    with pytest.raises(ValueError):
        index.derive(f"row:{h}:{intent}", ["event:manual"])
