"""Freeze deterministic predictions on public heldout-v1 inputs, without an oracle."""

import argparse
import hashlib
import platform
import subprocess
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from alpha import encoded
from alpha.lab import compare_key
from pipeline.batch.publish import decode, stamp
from pipeline.risk.development import pinned
from pipeline.risk.models import predict

MODELS = ("B0", "B1", "B2")
ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "wp/validation/study-plan.yaml"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def vector(case):
    now = stamp(case["decision_time"])
    if not datetime(2031, 1, 1, tzinfo=UTC) <= now < datetime(2031, 4, 1, tzinfo=UTC):
        raise ValueError("challenge dates")
    for h in case["history"]:
        when = stamp(h["event_time"])
        if not (
            now - timedelta(days=30) <= when < now - timedelta(days=1)
            and when <= stamp(h["available_at"]) <= now
            and h["recipient_id"] == case["recipient_id"]
        ):
            raise ValueError("unexpected history")
    n = len(case["history"])
    return [case["amount_vnd"], 0, 0, 0, n, 0, 0, 0, 0, 1, int(not n)]


def workload(args, source, hardware):
    return dict(
        owner="validation-v52",
        reviewer="custodian",
        commit=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        image_digest="native CPU, no container",
        dependency_lock=digest((ROOT / "requirements.txt").read_bytes()),
        model=args.models_pin,
        policy="offline only",
        feature="11 causal features, challenge.vector v1",
        topology="local batch",
        prompt="none",
        tool="pipeline.risk.models.predict",
        label_horizon="30 days",
        maturity_cutoff="2031-06-01T00:00:00Z",
        population="heldout-v1 simulated households",
        inclusion_rule="entire fixed pack",
        denominator_definition="all attempts for cost, mature binary labels for quality",
        comparison="B2 vs B0, B1 descriptive",
        tuning_budget="zero after development",
        tool_budget="one batch per treatment",
        gpu="unused",
        network="offline",
        os=platform.platform(),
        runtime=platform.python_version(),
        db_settings="no database",
        table_sizes="1440 households",
        graph_size="none",
        index_sizes="none",
        cache_protocol="no cache",
        payload_distribution="3 balanced VND amounts",
        evidence_distribution="5 balanced modes, ignored",
        missingness="device and payee absent",
        concurrent_mix="serial",
        arrival_pattern="single batch",
        ramp="none",
        deadlines="60 s total",
        timeouts="invalidate incomplete",
        faults="none injected",
        retention_replay="sealed, one opening",
        operating_point="0.001 primary, 0.01 descriptive",
        effect_margin="recall >=0.30",
        ni_margin="none",
        confidence_method="exact / paired Bonferroni",
        cost_price_snapshot=digest(
            (ROOT / "contracts/benchmark/cost.csv").read_bytes()
        ),
        currency="VND",
        profile="PROXY_ONLY",
        primary_endpoint="APP recall",
        subgroup_guardrails="cold, returning",
        dataset_hash=source,
        split_hash=args.cases_pin,
        case_pack_hash=args.pack_pin,
        rubric_hash=digest((ROOT / "research/assessment.py").read_bytes()),
        study_plan_hash=digest(PLAN.read_bytes()),
        eligible=1440,
        partitions=1,
        warmup_seconds=0,
        measurement_seconds=60,
        include_errors=True,
        stochastic=False,
        seeds=[52, 137],
        frozen_at=datetime.now(UTC).isoformat(),
        **hardware,
    )


def freeze(args):
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT):
        raise ValueError("clean checkout required")
    meta = decode(pinned(args.models / "manifest.json", args.models_pin))
    if meta["profile"] != "development-gaps-1m-v1" or meta["seed"] != 137:
        raise ValueError("wrong fit")
    cases = [decode(line) for line in pinned(args.cases, args.cases_pin).splitlines()]
    ids = [c["case_id"] for c in cases]
    if len(cases) != 1440 or len(set(ids)) != len(cases):
        raise ValueError("challenge coverage")
    matrix = [vector(c) for c in cases]
    shared = workload(
        args,
        meta["source_sha256"],
        dict(cpu=args.cpu, cpu_cores=args.cores, ram_mb=args.ram, disk=args.disk),
    )
    records = {m: dict(shared, treatment=m) for m in MODELS}
    if len({compare_key(r) for r in records.values()}) != 1:
        raise ValueError("unpaired")
    args.output.mkdir()
    (args.output / "workload.json").write_bytes(encoded(records).encode())
    start = time.monotonic()
    results = score(args.models, meta, ids, matrix)
    elapsed = time.monotonic() - start
    if elapsed > 60:
        raise TimeoutError("incomplete challenge")
    payload = encoded(
        dict(records=records, predictions=results, seconds=elapsed)
    ).encode()
    (args.output / "freeze.json").write_bytes(payload)
    print(digest(payload))


def score(models, meta, ids, matrix):
    results = {}
    for name in MODELS:
        model = decode(pinned(models / (name + ".json"), meta["sha256"][name]))
        if model["name"] != name or model["seed"] != 137:
            raise ValueError("model identity")
        scores = predict(model, matrix)
        results[name] = dict(
            thresholds=model["thresholds"],
            scores=dict(zip(ids, scores.tolist(), strict=True)),
        )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cases", "models", "output"):
        parser.add_argument(name, type=Path)
    for name in ("cases_pin", "pack_pin", "models_pin", "cpu", "disk"):
        parser.add_argument(name)
    parser.add_argument("cores", type=int)
    parser.add_argument("ram", type=int)
    freeze(parser.parse_args())
