import json
from datetime import datetime, timedelta
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from pipeline.batch.publish import digest
from pipeline.risk.continuous import SIM, prepare, train
from pipeline.risk.development import fit_candidates


def generate(output):
    return subprocess.check_output(
        [
            sys.executable,
            SIM / "continuous.py",
            output,
            "--seed",
            "42",
            "--profile",
            "small",
        ],
        text=True,
    ).strip()


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    root = tmp_path_factory.mktemp("continuous") / "development"
    pin = generate(root)
    assert pin == digest(root / "manifest.json")
    return root, pin


def test_reproducible_fit_with_history(dataset, tmp_path):
    root, pin = dataset
    assert generate(tmp_path / "second") == pin
    data, report = prepare(root, pin)
    assert report["accounts"] == 1000
    assert report["attempts"] == 20000
    assert (
        sum(report["supervised"].values()) + report["excluded"]["history_only"] == 20000
    )
    assert sum(report["eligible"].values()) + sum(report["excluded"].values()) == 20000
    assert set(report["eligible"]) == {"train", "validation", "calibration"}
    assert all(report["eligible"][k] > 0 for k in report["eligible"])
    assert all(
        report["excluded"][f"{s}/{label}"] > 0
        for s in report["eligible"]
        for label in ["unknown", "revoked"]
    )
    for x, y in data:
        assert len(x) == len(y) and set(y) == {0, 1}
    public = root / "runtime"
    for path in public.iterdir():
        assert path.name in {"manifest.json", "accounts.jsonl", "transfers.jsonl"}
        assert all(
            token not in path.read_bytes()
            for token in (b'"label"', b'"split"', b'"seed"')
        )
    events = [
        json.loads(line)
        for line in (public / "transfers.jsonl").read_bytes().splitlines()
    ]
    labels = {
        row["intent_id"]: row
        for row in map(json.loads, (root / "outcomes.jsonl").read_bytes().splitlines())
    }
    for split, start, (x, _) in zip(
        ("validation", "calibration"),
        ("2025-03-26", "2025-05-04"),
        data[1:],
        strict=True,
    ):
        current = [
            e
            for e in events
            if e["event_time"][:10] == start
            and labels[e["intent_id"]]["label"] in {"positive", "negative"}
        ]
        assert current
        used_history = False
        for i, event in enumerate(current):
            now = datetime.fromisoformat(event["event_time"])
            past = [
                e
                for e in events
                if e["sender_id"] == event["sender_id"]
                and now - timedelta(days=1)
                <= datetime.fromisoformat(e["event_time"])
                < now
                and datetime.fromisoformat(e["available_at"]) <= now
            ]
            assert x[i, 1] == len(past)
            assert x[i, 2] == sum(e["amount_vnd"] for e in past)
            used_history |= any(e["intent_id"] not in labels for e in past)
        assert used_history, split
    first = fit_candidates(data, report, tmp_path / "first", 137)
    assert first == fit_candidates(data, report, tmp_path / "repeat", 137)
    assert set(first["sha256"]) == {"B0", "B1", "B2"}
    for name, sha in first["sha256"].items():
        assert sha == digest(tmp_path / "first" / (name + ".json"))


def replace_first(path, fields):
    raw = path.read_bytes()
    first, rest = raw.split(b"\n", 1)
    path.write_bytes(json.dumps(json.loads(first) | fields).encode() + b"\n" + rest)


@pytest.mark.parametrize(
    "path,fields,reason",
    [
        ("outcomes.jsonl", {"split": "final"}, "label join"),
        ("outcomes.jsonl", {"maturity_at": "2025-02-01T00:00:00Z"}, "maturity"),
        (
            "outcomes.jsonl",
            {"known_at": "2025-01-01T00:00:00Z", "label": "positive"},
            "known time",
        ),
        ("outcomes.jsonl", {"intent_id": "wrong"}, "label join"),
        (
            "runtime/transfers.jsonl",
            {"available_at": "2024-12-31T23:59:59Z"},
            "timeline",
        ),
        ("runtime/transfers.jsonl", {"label": "positive"}, "runtime fields"),
        ("runtime/transfers.jsonl", {"sender_id": "wrong"}, "account reference"),
        ("runtime/transfers.jsonl", {"tenant_id": "wrong"}, "scope"),
    ],
)
def test_corruption_even_with_new_pin(dataset, tmp_path, path, fields, reason):
    source, pin = dataset
    root = shutil.copytree(source, tmp_path / "damaged")
    replace_first(root / path, fields)
    with pytest.raises(ValueError):
        prepare(root, pin)
    private = root / "manifest.json"
    if path == "outcomes.jsonl":
        replace_first(private, {"outcomes_sha256": digest(root / path)})
    else:
        public = root / "runtime/manifest.json"
        hashes = json.loads(public.read_bytes())["sha256"]
        replace_first(
            public, {"sha256": hashes | {Path(path).name: digest(root / path)}}
        )
        replace_first(private, {"runtime_sha256": digest(public)})
    with pytest.raises(ValueError, match=reason):
        prepare(root, digest(private))


@pytest.mark.parametrize("mode", ["extra", "missing", "tamper", "unknown_file"])
def test_complete_label_inventory(dataset, tmp_path, mode):
    source, pin = dataset
    root = shutil.copytree(source, tmp_path / "input")
    labels = root / "outcomes.jsonl"
    raw = labels.read_bytes().splitlines(keepends=True)
    if mode == "unknown_file":
        (root / "runtime/oracle.jsonl").write_bytes(b"")
    elif mode == "tamper":
        labels.write_bytes(b"".join(raw) + b" ")
    else:
        labels.write_bytes(b"".join(raw + [raw[0]] if mode == "extra" else raw[:-1]))
        replace_first(root / "manifest.json", {"outcomes_sha256": digest(labels)})
        pin = digest(root / "manifest.json")
    with pytest.raises(ValueError):
        prepare(root, pin)


def test_cannot_publish_to_runtime(dataset):
    root, pin = dataset
    with pytest.raises(ValueError, match="model inside dataset"):
        train(root, pin, root / "runtime/model", 137)
    assert not (root / "runtime/model").exists()


@pytest.mark.parametrize("mode", ["runtime", "candidate", "extra"])
def test_staging_drift(monkeypatch, dataset, tmp_path, mode):
    from pipeline.risk import continuous

    source, pin = dataset
    root = shutil.copytree(source, tmp_path / "input")
    original = continuous.fit_candidates

    def drift(data, report, output, seed):
        result = original(data, report, output, seed)
        path = {
            "runtime": root / "runtime/accounts.jsonl",
            "candidate": output / "B1.json",
            "extra": output / "private.jsonl",
        }[mode]
        path.write_bytes(b"unexpected")
        return result

    monkeypatch.setattr(continuous, "fit_candidates", drift)
    output = tmp_path / "published"
    with pytest.raises(ValueError):
        train(root, pin, output, 137)
    assert not output.exists()
