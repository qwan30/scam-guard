import io
from hashlib import sha256

import pytest

from pipeline.batch.publish import Rejected, decode
from research.benchmark_audit import checked_rows, verified_bytes


def test_stream_hash_and_duplicate_keys(tmp_path):
    original = b'{"known_at":null}\n'
    pin = sha256(original).hexdigest()
    assert list(checked_rows(io.BytesIO(original), pin)) == [{"known_at": None}]
    with pytest.raises(Rejected, match="record_digest"):
        list(checked_rows(io.BytesIO(original * 2), pin))
    ambiguous = b'{"label":"positive","label":"unknown"}\n'
    with pytest.raises(Rejected, match="duplicate_field"):
        list(checked_rows(io.BytesIO(ambiguous), sha256(ambiguous).hexdigest()))
    path = tmp_path / "manifest.json"
    path.write_bytes(ambiguous)
    with pytest.raises(Rejected, match="pins"):
        verified_bytes(path, pin)


def test_million_profile_export(tmp_path, monkeypatch):
    import runpy
    import sys
    from research.benchmark_audit import GENERATOR

    simulator = runpy.run_path(str(GENERATOR))
    profiles = simulator["PROFILES"]
    assert profiles["development-1m"] == profiles["benchmark"] == (1000000, 50000)
    profiles["development-1m"] = (100, 1000)
    pins = []
    for subdir in ("a", "b"):
        root = tmp_path / subdir
        monkeypatch.setattr(
            sys,
            "argv",
            [
                str(GENERATOR),
                "--output",
                str(root),
                "--seed",
                "52",
                "--profile",
                "development-1m",
            ],
        )
        simulator["main"]()
        export = root / "development"
        pins.append((export / "manifest.json").read_bytes())
        events = (export / "attempts.jsonl").read_bytes().splitlines()
        outcomes = (export / "outcomes.jsonl").read_bytes().splitlines()
        assert len(events) == len(outcomes) == 80
        assert (
            events == (root / "runtime/transfers.jsonl").read_bytes().splitlines()[:80]
        )
        assert [decode(o)["split"] for o in outcomes] == ["train"] * 60 + [
            "validation"
        ] * 10 + ["calibration"] * 10
        assert [decode(events[i])["event_time"] for i in (0, 60, 70)] == [
            "2025-01-01T00:00:00Z",
            "2025-03-26T00:00:00Z",
            "2025-05-04T00:00:00Z",
        ]
    assert pins[0] == pins[1]
    monkeypatch.setattr(
        sys,
        "argv",
        [
            str(GENERATOR),
            "--output",
            str(tmp_path / "bad"),
            "--seed",
            "52",
            "--profile",
            "benchmark",
            "--maturity-gaps",
        ],
    )
    with pytest.raises(SystemExit):
        simulator["main"]()


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"split": "final"}, "development_split"),
        ({"known_at": "2025-01-30T00:00:00Z"}, "maturity"),
        ({"household": 3}, "development_split"),
        ({"label": "unknown"}, "unknown"),
        ({}, "development_size"),
    ],
)
def test_bad_export(tmp_path, change, reason):
    import json
    from uuid import uuid4
    from research.benchmark_audit import audit_development, GENERATOR, digest

    fixture_id = str(uuid4())
    at = "2025-01-01T00:00:00Z"
    tx = dict(
        schema_version=1,
        tenant_id=fixture_id,
        intent_id=fixture_id,
        sender_id=fixture_id,
        recipient_id=fixture_id,
        amount_vnd=1000,
        device_id=fixture_id,
        evidence_id=None,
        event_time=at,
        available_at=at,
    )
    outcome = dict(
        intent_id=fixture_id,
        label="negative",
        known_at="2025-01-31T00:00:00Z",
        split="train",
    )
    outcome.update(change)
    files = {}
    for name, data in (("attempts.jsonl", tx), ("outcomes.jsonl", outcome)):
        (tmp_path / name).write_text(json.dumps(data))
        files[name] = digest(tmp_path / name)
    meta = dict(
        profile="development-gaps-1m-v1",
        generator=digest(GENERATOR),
        tenant_id=fixture_id,
        cutoff="2025-06-12T00:00:00Z",
        sha256=files,
    )
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(meta))
    with pytest.raises(Rejected, match=reason):
        audit_development(tmp_path, digest(manifest))
