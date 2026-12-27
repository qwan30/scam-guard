"""Development export and training boundary, using only original synthetic data."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from pipeline.risk.development import prepare, train


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    root = tmp_path_factory.mktemp("data")
    world = root / "world"
    generator = (
        Path(__file__).resolve().parents[2] / "simulator/sentinel-pay-sim/generate.py"
    )
    subprocess.run(
        [
            sys.executable,
            str(generator),
            "--output",
            str(world),
            "--seed",
            "42",
            "--maturity-gaps",
        ],
        check=True,
    )
    dev = world / "development"
    assert set(json.loads((dev / "manifest.json").read_bytes())) == {
        "profile",
        "generator",
        "tenant_id",
        "sha256",
        "cutoff",
    }
    assert {p.name for p in dev.iterdir()} == {
        "manifest.json",
        "attempts.jsonl",
        "outcomes.jsonl",
    }
    assert all(
        json.loads(row)["split"] != "final"
        for row in (dev / "outcomes.jsonl").read_bytes().splitlines()
    )
    assert len((dev / "attempts.jsonl").read_bytes().splitlines()) == 16000
    return dev


def test_reproduce_without_oracle(dataset, tmp_path):
    root = shutil.copytree(dataset, tmp_path / "input")
    pin = digest(root / "manifest.json")
    a = train(root, pin, tmp_path / "first", 137)
    b = train(root, pin, tmp_path / "second", 137)
    assert a == b
    assert sum(a["eligible"].values()) + sum(a["excluded"].values()) == 16000
    assert a["excluded"]["train/revoked"] == 1
    for name in ["B0", "B1", "B2"]:
        assert digest(tmp_path / "first" / (name + ".json")) == a["sha256"][name]
    with pytest.raises(FileExistsError):
        train(root, pin, tmp_path / "first", 137)


def test_scaled_profile_requires_full_cohort(dataset, tmp_path):
    root = shutil.copytree(dataset, tmp_path / "input")
    manifest = root / "manifest.json"
    meta = json.loads(manifest.read_bytes())
    meta["profile"] = "development-gaps-1m-v1"
    manifest.write_text(json.dumps(meta), encoding="utf8")
    with pytest.raises(ValueError, match="incomplete development cohort"):
        prepare(root, digest(manifest))


@pytest.mark.parametrize(
    "filename,changes,error",
    [
        ("attempts.jsonl", dict(schema_version=True), "schema"),
        ("outcomes.jsonl", dict(split="final"), "forbidden partition"),
        ("outcomes.jsonl", dict(split="calibration"), "partition bounds"),
        (
            "outcomes.jsonl",
            dict(known_at="2025-06-12T00:00:00Z", label="negative"),
            "immature label",
        ),
        (
            "outcomes.jsonl",
            dict(known_at="2025-01-02T00:00:00Z", label="positive"),
            "immature label",
        ),
        ("outcomes.jsonl", dict(intent_id="wrong"), "identity"),
        ("outcomes.jsonl", dict(scenario="canary"), "schema"),
    ],
)
def test_reject_unsafe_export(dataset, tmp_path, filename, changes, error):
    root = shutil.copytree(dataset, tmp_path / "input")
    data = root / filename
    manifest = root / "manifest.json"
    meta = json.loads(manifest.read_bytes())
    first, rest = data.read_bytes().split(b"\n", 1)
    data.write_bytes(json.dumps(json.loads(first) | changes).encode() + b"\n" + rest)
    with pytest.raises(ValueError, match="digest mismatch"):
        prepare(root, digest(manifest))
    meta["sha256"][data.name] = digest(data)
    manifest.write_text(json.dumps(meta), encoding="utf8")
    with pytest.raises(ValueError, match=error):
        prepare(root, digest(manifest))
