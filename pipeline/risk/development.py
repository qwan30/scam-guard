"""Fit only on a pinned development export. No access to the final oracle is required."""

import argparse
from collections import Counter
from datetime import UTC, datetime, timedelta
import hashlib
from itertools import tee
import json
from pathlib import Path
import tempfile
from uuid import UUID

import numpy as np

from pipeline.batch.publish import decode, stamp
from pipeline.risk.features import rows
from pipeline.risk.models import fit

START = datetime(2025, 1, 1, tzinfo=UTC)
DAY = timedelta(days=1)
WINDOWS = {
    "train": (0, 54, 84),
    "validation": (84, 93, 123),
    "calibration": (123, 132, 162),
}
COUNTS = {"train": 12000, "validation": 2000, "calibration": 2000}
PROFILES = {
    "development-gaps-v1": COUNTS,
    "development-gaps-1m-v1": {k: n * 50 for k, n in COUNTS.items()},
}


def pinned(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("digest mismatch")
    return data


def _records(path, expected):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError("digest mismatch")
        stream.seek(0)
        digest = hashlib.sha256()
        for line in stream:
            digest.update(line)
            yield decode(line)
        if digest.hexdigest() != expected:
            raise ValueError("digest mismatch")


def prepare(root, pin):
    meta = decode(pinned(root / "manifest.json", pin))
    if (
        set(meta) != {"profile", "generator", "tenant_id", "sha256", "cutoff"}
        or meta["profile"] not in PROFILES
        or stamp(meta["cutoff"]) != START + 162 * DAY
        or str(UUID(meta["tenant_id"])) != meta["tenant_id"]
        or set(meta["sha256"]) != {"attempts.jsonl", "outcomes.jsonl"}
    ):
        raise ValueError("development manifest")
    attempts, truth = (
        _records(root / name, meta["sha256"][name])
        for name in ("attempts.jsonl", "outcomes.jsonl")
    )
    counts = Counter()
    excluded = Counter()
    chunks = {s: ([], []) for s in WINDOWS}
    features_input, events = tee(attempts)
    for (key, features), event, outcome in zip(
        rows(features_input), events, truth, strict=True
    ):
        if (
            key != event["intent_id"]
            or key != outcome["intent_id"]
            or event["tenant_id"] != meta["tenant_id"]
            or type(event.get("schema_version")) is not int
            or event["schema_version"] != 1
            or set(outcome) != {"intent_id", "label", "known_at", "split"}
        ):
            raise ValueError("identity or schema")
        at = stamp(event["event_time"])
        split = outcome["split"]
        if split not in WINDOWS:
            raise ValueError("forbidden partition")
        start, end, cutoff = WINDOWS[split]
        if not START + start * DAY <= at < START + end * DAY:
            raise ValueError("partition bounds")
        counts[split] += 1
        label = outcome["label"]
        if label == "unknown" and outcome["known_at"] is None:
            excluded[split + "/unknown"] += 1
            continue
        known = stamp(outcome["known_at"])
        if known != at + 30 * DAY or known >= START + cutoff * DAY:
            raise ValueError("immature label")
        if label == "revoked":
            excluded[split + "/revoked"] += 1
            continue
        if label not in ("negative", "positive"):
            raise ValueError("label")
        x, y = chunks[split]
        x.append(features)
        y.append(int(label == "positive"))
    if counts != PROFILES[meta["profile"]]:
        raise ValueError("incomplete development cohort")
    return [(np.asarray(x), np.asarray(y)) for x, y in chunks.values()], dict(excluded)


def train(root, pin, output, seed):
    data, excluded = prepare(root, pin)
    report = dict(
        profile=decode(pinned(root / "manifest.json", pin))["profile"],
        source_sha256=pin,
        excluded=excluded,
        eligible={s: len(y) for s, (_, y) in zip(WINDOWS, data, strict=True)},
    )
    return fit_candidates(data, report, output, seed)


def fit_candidates(data, report, output, seed):
    report = dict(report, seed=seed, sha256={})
    if any(p.is_symlink() or p.is_junction() for p in output.parents):
        raise ValueError("linked parent")
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists() or output.is_symlink() or output.is_junction():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        folder = Path(staging) / "candidates"
        folder.mkdir()
        for name in ("B0", "B1", "B2"):
            candidate = fit(name, *data, seed)
            artifact = json.dumps(candidate, allow_nan=False, sort_keys=True).encode()
            (folder / (name + ".json")).write_bytes(artifact)
            report["sha256"][name] = hashlib.sha256(artifact).hexdigest()
        (folder / "manifest.json").write_text(
            json.dumps(report, sort_keys=True), encoding="utf8"
        )
        folder.rename(output)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("pin")
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, required=True)
    print(json.dumps(train(**vars(parser.parse_args())), sort_keys=True))
