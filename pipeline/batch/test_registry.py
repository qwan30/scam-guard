import json
from dataclasses import replace
from time import time

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from pipeline.batch.publish import Rejected
from pipeline.batch.registry import Approval, Registry
from pipeline.batch.test_publish import setup_batch, tenant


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
