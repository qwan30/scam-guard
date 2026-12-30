"""Verify a continuous synthetic development export before any B0–B2 fitting."""

import argparse
from collections import Counter
from datetime import timedelta
import hashlib
from itertools import tee
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from pipeline.batch.publish import (
    Grant,
    decode,
    digest,
    identifier,
    require,
    scope,
    stamp,
)
from pipeline.risk.baseline import require_directory, verify_files
from pipeline.risk.development import START, DAY, WINDOWS, pinned, fit_candidates
from pipeline.risk.features import rows

SIM = Path(__file__).resolve().parents[2] / "simulator/sentinel-pay-sim"
SIZES = {"small": (20000, 1000), "scale": (1000000, 50000)}
TRANSFER = {
    "schema_version",
    "tenant_id",
    "intent_id",
    "device_id",
    "sender_id",
    "recipient_id",
    "amount_vnd",
    "event_time",
    "available_at",
    "evidence_id",
}


def records(path, expected):
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for line in stream:
            hasher.update(line)
            yield decode(line)
    require(hasher.hexdigest() == expected, "record digest")


def manifests(root, pin):
    require(
        not any(p.is_symlink() or p.is_junction() for p in root.parents), "linked root"
    )
    require_directory(root, {"manifest.json", "runtime", "outcomes.jsonl"})
    require_directory(
        root / "runtime", {"manifest.json", "accounts.jsonl", "transfers.jsonl"}
    )
    for path in [
        root / "manifest.json",
        root / "outcomes.jsonl",
        root / "runtime/manifest.json",
    ]:
        require(path.is_file() and not path.is_symlink(), "input file")
    meta = decode(pinned(root / "manifest.json", pin))
    require(
        set(meta)
        == {
            "profile",
            "size",
            "seed",
            "generator",
            "base",
            "cutoff",
            "runtime_sha256",
            "outcomes_sha256",
        }
        and meta["profile"] == "continuous-v1"
        and meta["size"] in SIZES
        and type(meta["seed"]) is int
        and meta["generator"] == digest(SIM / "continuous.py")
        and meta["base"] == digest(SIM / "generate.py")
        and stamp(meta["cutoff"]) == START + 162 * DAY,
        "development manifest",
    )
    size, count = SIZES[meta["size"]]
    runtime = root / "runtime"
    manifest = decode(pinned(runtime / "manifest.json", meta["runtime_sha256"]))
    grant = Grant(
        identifier(manifest["tenant_id"]), "continuous-v1", meta["runtime_sha256"]
    )
    scope(manifest, grant)
    require(
        set(manifest) == {"schema_version", "tenant_id", "counts", "sha256"}
        and manifest["counts"] == {"transfers.jsonl": size, "accounts.jsonl": count}
        and all(type(v) is int for v in manifest["counts"].values())
        and set(manifest["sha256"]) == set(manifest["counts"]),
        "runtime manifest",
    )
    verify_files(
        runtime, manifest["sha256"] | {"manifest.json": meta["runtime_sha256"]}
    )
    return meta, grant, manifest["sha256"], size, count


def history(root, grant, hashes, size, count):
    accounts = set()
    for row in records(root / "accounts.jsonl", hashes["accounts.jsonl"]):
        scope(row, grant)
        require(
            set(row) == {"schema_version", "tenant_id", "account_id"}, "account fields"
        )
        account = identifier(row["account_id"])
        require(account not in accounts, "duplicate account")
        accounts.add(account)
    require(len(accounts) == count, "accounts")
    n = 0
    for i, row in enumerate(
        records(root / "transfers.jsonl", hashes["transfers.jsonl"])
    ):
        scope(row, grant)
        require(set(row) == TRANSFER and row["evidence_id"] is None, "runtime fields")
        identifier(row["intent_id"])
        identifier(row["device_id"])
        require(
            row["sender_id"] in accounts
            and row["recipient_id"] in accounts
            and row["sender_id"] != row["recipient_id"],
            "account reference",
        )
        require(
            type(row["amount_vnd"]) is int and 0 < row["amount_vnd"] <= 20000000, "VND"
        )
        at = stamp(row["event_time"])
        require(
            i < size
            and at == START + timedelta(seconds=i * 162 * 86400 // size)
            and at <= stamp(row["available_at"]) < at + DAY,
            "timeline",
        )
        n += 1
        yield row
    require(n == size, "attempts")


def target(outcome, key, split, at):
    require(
        outcome is not None
        and set(outcome) == {"intent_id", "label", "known_at", "maturity_at", "split"}
        and outcome["intent_id"] == key
        and outcome["split"] == split,
        "label join",
    )
    label = outcome["label"]
    require(label in {"unknown", "revoked", "positive", "negative"}, "label")
    maturity = stamp(outcome["maturity_at"])
    require(
        maturity == at + 30 * DAY and maturity < START + WINDOWS[split][2] * DAY,
        "maturity",
    )
    require(
        outcome["known_at"] == (None if label == "unknown" else outcome["maturity_at"]),
        "known time",
    )
    return label


def prepare(root, pin):
    meta, grant, hashes, size, count = manifests(root, pin)
    events, features = tee(history(root / "runtime", grant, hashes, size, count))
    require(
        digest(root / "outcomes.jsonl") == meta["outcomes_sha256"], "outcomes digest"
    )
    outcomes = records(root / "outcomes.jsonl", meta["outcomes_sha256"])
    chunks = {split: ([], []) for split in WINDOWS}
    excluded, totals, warm = Counter(), Counter(), Counter()
    for event, (key, values) in zip(events, rows(features), strict=True):
        require(key == event["intent_id"], "duplicate transfer")
        at = stamp(event["event_time"])
        day = (at - START).days
        split = next(
            (s for s, (start, end, _) in WINDOWS.items() if start <= day < end), None
        )
        if split is None:
            excluded["history_only"] += 1
            continue
        label = target(next(outcomes, None), key, split, at)
        totals[split] += 1
        if label in {"unknown", "revoked"}:
            excluded[split + "/" + label] += 1
            continue
        x, y = chunks[split]
        x.append(values)
        y.append(int(label == "positive"))
        warm[split] += int(values[1] > 0)
    require(next(outcomes, None) is None, "extra label")
    data = [(np.asarray(x), np.asarray(y)) for x, y in chunks.values()]
    eligible = {s: len(y) for s, (_, y) in chunks.items()}
    require(sum(eligible.values()) + sum(excluded.values()) == size, "cohort")
    require(all(set(y) == {0, 1} for _, y in chunks.values()), "label classes")
    return data, dict(
        profile=meta["profile"],
        source_sha256=pin,
        runtime_sha256=grant.manifest_sha256,
        attempts=size,
        accounts=count,
        cutoff=meta["cutoff"],
        supervised=dict(totals),
        eligible=eligible,
        excluded=dict(excluded),
        prior_sender_24h=dict(warm),
    )


def train(root, pin, output, seed):
    require(not output.resolve().is_relative_to(root.resolve()), "model inside dataset")
    require(
        not any(p.is_symlink() or p.is_junction() for p in output.parents),
        "linked parent",
    )
    if output.exists() or output.is_symlink() or output.is_junction():
        raise FileExistsError(output)
    data, report = prepare(root, pin)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as folder:
        candidates = Path(folder) / "models"
        result = fit_candidates(data, report, candidates, seed)
        require(set(result["sha256"]) == {"B0", "B1", "B2"}, "candidate inventory")
        expected = {name + ".json": value for name, value in result["sha256"].items()}
        expected["manifest.json"] = hashlib.sha256(
            json.dumps(result, sort_keys=True).encode()
        ).hexdigest()
        verify_files(candidates, expected)
        meta, *_ = manifests(root, pin)
        require(
            digest(root / "outcomes.jsonl") == meta["outcomes_sha256"],
            "outcomes digest",
        )
        candidates.rename(output)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("pin")
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", required=True, type=int)
    args = parser.parse_args()
    print(json.dumps(train(**vars(args)), sort_keys=True))
