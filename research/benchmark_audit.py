"""Offline synthetic fixture audit. No model scoring or threshold selection."""

import argparse
import hashlib
import io
from collections import Counter
from datetime import datetime, timedelta, UTC
import json
from pathlib import Path

import pyarrow.parquet as pq

from pipeline.batch.publish import (
    decode,
    digest,
    identifier,
    require,
    schema,
    scope,
    stamp,
    Grant,
)


def verified_bytes(path, pin):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == pin, "pins")
    return data


def checked_rows(stream, pin):
    hasher = hashlib.sha256()
    for line in stream:
        hasher.update(line)
        yield decode(line)
    require(hasher.hexdigest() == pin, "record_digest")


GENERATOR = (
    Path(__file__).resolve().parents[1] / "simulator/sentinel-pay-sim/generate.py"
)
WP03_GENERATOR = "e86d9441747ba722064f9c98ef825e9b561abccc80207b1d1f2eed335856387e"


def audit_development(root, pin):
    files = {"attempts.jsonl", "outcomes.jsonl"}
    require({p.name for p in root.iterdir()} == files | {"manifest.json"}, "inventory")
    meta = decode(verified_bytes(root / "manifest.json", pin))
    start = datetime(2025, 1, 1, tzinfo=UTC)
    require(
        set(meta) == {"generator", "tenant_id", "profile", "cutoff", "sha256"}
        and meta["generator"] == digest(GENERATOR)
        and meta["profile"] == "development-gaps-1m-v1"
        and stamp(meta["cutoff"]) == start + timedelta(days=162)
        and set(meta["sha256"]) == files,
        "development_manifest",
    )
    grant = Grant(identifier(meta["tenant_id"]), meta["profile"], pin)
    fields = (set(schema.names) - {"day", "source_line"}) | {"schema_version"}
    splits = ("train", "validation", "calibration")
    stats = {s: Counter() for s in splits}
    seen = set()
    with (
        (root / "attempts.jsonl").open("rb") as attempts,
        (root / "outcomes.jsonl").open("rb") as outcomes,
    ):
        events = checked_rows(attempts, meta["sha256"]["attempts.jsonl"])
        labels = checked_rows(outcomes, meta["sha256"]["outcomes.jsonl"])
        for i, (tx, outcome) in enumerate(zip(events, labels, strict=True)):
            require(i < 800000, "development_size")
            scope(tx, grant)
            require(set(tx) == fields, "attempt_fields")
            intent = identifier(tx["intent_id"])
            require(intent not in seen and outcome["intent_id"] == intent, "identity")
            seen.add(intent)
            phase = (i >= 600000) + (i >= 700000)
            split = splits[phase]
            require(
                set(outcome) == {"intent_id", "label", "known_at", "split"}
                and outcome["split"] == split,
                "development_split",
            )
            at = stamp(tx["event_time"])
            cutoff = start + timedelta(days=(84, 123, 162)[phase])
            available = stamp(tx["available_at"])
            require(
                at
                == start + timedelta(days=30 * phase, seconds=i * 90 * 86400 // 1000000)
                and at <= available < cutoff,
                "timeline",
            )
            label = outcome["label"]
            require(label in {"unknown", "revoked", "negative", "positive"}, "label")
            if label == "unknown":
                require(outcome["known_at"] is None, "unknown")
            else:
                known = stamp(outcome["known_at"])
                require(known == at + timedelta(days=30) and known < cutoff, "maturity")
            counts = stats[split]
            counts["attempts"] += 1
            counts[label] += 1
            counts["late"] += available > at
            counts["missing_evidence"] += tx["evidence_id"] is None
    require(len(seen) == 800000, "development_size")
    return dict(
        development_sha256=pin,
        counts=stats,
        eligible_before_next_split={
            s: c["positive"] + c["negative"] for s, c in stats.items()
        },
    )


def audit(root, pin, snapshot, release):
    private = root / "offline" / "manifest.json"
    public = snapshot / "manifest.json"
    meta = decode(verified_bytes(private, pin))
    report = decode(verified_bytes(public, release))
    require(
        meta["config"]["profile"] == "benchmark"
        and not meta["config"]["maturity_gaps"],
        "profile",
    )
    require(
        meta["generator"] in {digest(GENERATOR), WP03_GENERATOR},
        "generator",
    )
    for base, inventory, excluded in [
        (root, meta["sha256"], private),
        (snapshot, report["artifacts"], public),
    ]:
        actual = {
            p.relative_to(base).as_posix(): digest(p)
            for p in base.rglob("*")
            if p.is_file() and p != excluded
        }
        require(actual == inventory, "inventory")
    for name in ("accounts.jsonl", "transfers.jsonl", "manifest.json"):
        require(
            meta["sha256"]["runtime/" + name] == report["artifacts"]["raw/" + name],
            "source",
        )
    require(
        report["manifest_sha256"] == meta["sha256"]["runtime/manifest.json"], "scope"
    )

    def row_count(path):
        pin = report["artifacts"][path.relative_to(snapshot).as_posix()]
        return pq.ParquetFile(io.BytesIO(verified_bytes(path, pin))).metadata.num_rows

    require(
        row_count(snapshot / "accounts.parquet") == report["accounts"] == 50000,
        "accounts",
    )
    parts = list((snapshot / "curated").rglob("*.parquet"))
    require(
        sum(row_count(p) for p in parts) == report["transfers"] == 1000000,
        "attempts",
    )
    start = datetime(2025, 1, 1, tzinfo=UTC)
    splits = ("train", "validation", "calibration", "final")
    counts = Counter()
    mature = Counter()
    images = {p.stem for p in (root / "evidence").glob("*.png")}
    require(len(images) == 2200, "image_count")
    with (
        (root / "runtime/transfers.jsonl").open("rb") as transfers,
        (root / "offline/oracle.jsonl").open("rb") as oracle,
        (root / "evidence/items.jsonl").open("rb") as evidence,
    ):
        events = checked_rows(transfers, meta["sha256"]["runtime/transfers.jsonl"])
        labels = checked_rows(oracle, meta["sha256"]["offline/oracle.jsonl"])
        items = checked_rows(evidence, meta["sha256"]["evidence/items.jsonl"])
        for i, (tx, truth) in enumerate(zip(events, labels, strict=True)):
            at = stamp(tx["event_time"])
            require(
                at == start + timedelta(seconds=i * 90 * 86400 // 1000000), "timeline"
            )
            day = (at - start).days
            phase = sum(day >= d for d in (54, 63, 72))
            split = splits[phase]
            require(
                truth["split"] == split and tx["intent_id"] == truth["intent_id"],
                "split",
            )
            counts[split] += 1
            require(
                truth["label"] in {"positive", "negative", "unknown", "revoked"},
                "label",
            )
            if truth["label"] == "unknown":
                require(truth["known_at"] is None, "unknown")
            else:
                known = stamp(truth["known_at"])
                require(known == at + timedelta(days=30), "maturity")
                if (
                    phase < 3
                    and truth["label"] != "revoked"
                    and known < start + timedelta(days=(54, 63, 72)[phase])
                ):
                    mature[split] += 1
            counts["late"] += stamp(tx["available_at"]) > at
            eid = tx["evidence_id"]
            require(truth["consent"] is (eid is not None), "consent")
            if eid is None:
                counts["missing_evidence"] += 1
            else:
                item = next(items)
                require(
                    item["intent_id"] == tx["intent_id"]
                    and item["tenant_id"] == tx["tenant_id"]
                    and item["evidence_id"] == eid
                    and item["consent"] is True
                    and stamp(item["available_at"]) >= at,
                    "evidence",
                )
                images.discard(eid)
        require(not images and next(items, None) is None, "unused_evidence")
    require([counts[s] for s in splits] == [600000, 100000, 100000, 200000], "splits")
    require(
        all(counts[k] == report[k] for k in ("late", "missing_evidence"))
        and report["duplicates"] == 0,
        "dq",
    )
    return dict(
        world_sha256=pin,
        publication_sha256=release,
        runtime_sha256=report["manifest_sha256"],
        accounts=report["accounts"],
        attempts=report["transfers"],
        images=2200,
        counts=dict(counts),
        eligible_before_next_split={s: mature[s] for s in splits[:-1]},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("pin")
    parser.add_argument("snapshot", type=Path, nargs="?")
    parser.add_argument("release", nargs="?")
    parser.add_argument("--development", action="store_true")
    args = parser.parse_args()
    if args.development:
        if args.snapshot or args.release:
            parser.error(
                "development audit requires only the development directory and pin"
            )
        result = audit_development(args.root, args.pin)
    else:
        if not args.snapshot or not args.release:
            parser.error("benchmark audit requires the snapshot and release pin")
        result = audit(args.root, args.pin, args.snapshot, args.release)
    print(json.dumps(result, indent=2))
