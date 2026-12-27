"""Exercise the Make target's actual development bundle and failure boundaries."""

import hashlib
import json
from pathlib import Path

import pytest

from pipeline.risk import baseline


def test_reproducible_bundle_without_final_outputs(tmp_path):
    first = baseline.build(tmp_path)
    bundle = tmp_path / first
    assert {f.name for f in bundle.iterdir()} == {"development", "candidates"}
    assert {f.name for f in (bundle / "development").iterdir()} == {
        "attempts.jsonl",
        "outcomes.jsonl",
        "manifest.json",
    }
    candidates = bundle / "candidates"
    raw = (candidates / "manifest.json").read_bytes()
    assert first == hashlib.sha256(raw).hexdigest()
    meta = json.loads(raw)
    assert meta["source_sha256"] == baseline.DEVELOPMENT_PIN
    assert (
        hashlib.sha256(
            (bundle / "development" / "manifest.json").read_bytes()
        ).hexdigest()
        == baseline.DEVELOPMENT_PIN
    )
    assert set(meta["sha256"]) == {"B0", "B1", "B2"}
    for name, digest in meta["sha256"].items():
        assert (
            hashlib.sha256((candidates / (name + ".json")).read_bytes()).hexdigest()
            == digest
        )
    assert baseline.build(tmp_path) == first
    broken = candidates / "B1.json"
    broken.write_bytes(b"untrusted")
    with pytest.raises(ValueError, match="bundle conflict"):
        baseline.build(tmp_path)
    assert broken.read_bytes() == b"untrusted"
    assert list(tmp_path.iterdir()) == [bundle]


def test_generator_drift_fails_before_fitting(tmp_path, monkeypatch):
    monkeypatch.setattr(baseline, "DEVELOPMENT_PIN", "0" * 64)
    with pytest.raises(ValueError, match="development export"):
        baseline.build(tmp_path)
    assert not list(tmp_path.iterdir())


def test_unlisted_development_file_blocks_fit(tmp_path, monkeypatch):
    original = baseline.subprocess.run

    def inject(args, **kwargs):
        original(args, **kwargs)
        world = Path(args[args.index("--output") + 1])
        (world / "development" / "oracle.jsonl").write_text("unexpected")

    monkeypatch.setattr(baseline.subprocess, "run", inject)
    monkeypatch.setattr(
        baseline, "train", lambda *args: pytest.fail("unexpected training")
    )
    with pytest.raises(ValueError, match="bundle conflict"):
        baseline.build(tmp_path)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("change", ["candidate", "source", "extra"])
def test_staging_drift_blocks_publication(tmp_path, monkeypatch, change):
    def drift(dev, pin, folder, seed):
        folder.mkdir()
        report = {"source_sha256": pin, "sha256": {}}
        for name in ["B0", "B1", "B2"]:
            (folder / (name + ".json")).write_bytes(b"model")
            report["sha256"][name] = hashlib.sha256(b"model").hexdigest()
        (folder / "manifest.json").write_bytes(
            json.dumps(report, sort_keys=True).encode()
        )
        targets = {
            "candidate": folder / "B2.json",
            "source": dev / "attempts.jsonl",
            "extra": folder / "final.csv",
        }
        targets[change].write_bytes(b"unexpected")
        return report

    monkeypatch.setattr(baseline, "train", drift)
    with pytest.raises(ValueError, match="bundle conflict"):
        baseline.build(tmp_path)
    assert not list(tmp_path.iterdir())
