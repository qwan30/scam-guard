"""Custodian-only aggregate assessment of a pinned challenge. Never print the oracle."""

import argparse
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
from scipy.stats import binomtest
from sklearn.metrics import average_precision_score

from alpha import encoded
from alpha.lab import check_results, compare_key
from pipeline.batch.publish import decode, stamp
from pipeline.risk.development import pinned
from research.challenge import MODELS, PLAN, digest, vector, score
from research.heldout import pack


def interval(k, n, confidence=0.95):
    return list(binomtest(int(k), int(n)).proportion_ci(confidence))


def paired(a, b):
    n = len(a)
    gain, loss = int(sum(b & ~a)), int(sum(a & ~b))
    low, high = interval(gain, n, 0.975)
    lo, hi = interval(loss, n, 0.975)
    return dict(
        gain=gain,
        loss=loss,
        n=n,
        difference=(gain - loss) / n,
        ci=[low - hi, high - lo],
    )


def summary(y, p, threshold, budget):
    predicted = p >= threshold
    pos, neg = int(sum(y)), int(sum(~y))
    tp, fp = int(sum(predicted & y)), int(sum(predicted & ~y))
    return dict(
        positive=pos,
        negative=neg,
        tp=tp,
        fp=fp,
        recall=tp / pos,
        fpr=fp / neg,
        recall_below_target=tp / pos < 0.30,
        fpr_over_budget=fp / neg > budget,
        recall_ci=interval(tp, pos),
        fpr_ci=interval(fp, neg),
    )


def quality(y, p, cold, thresholds):
    bins = np.minimum((p * 10).astype(int), 9)
    ece = sum(abs(float((y[bins == i] - p[bins == i]).sum())) for i in range(10)) / len(
        y
    )
    return dict(
        ap=float(average_precision_score(y, p)),
        brier=float(np.mean((p - y) ** 2)),
        ece=ece,
        points={
            rate: {
                label: summary(y[use], p[use], threshold, float(rate))
                for label, use in (
                    ("all", np.ones(len(y), dtype=bool)),
                    ("cold", cold),
                    ("returning", ~cold),
                )
            }
            for rate, threshold in thresholds.items()
        },
    )


def validate(frozen, cases, pack_pin, cases_pin):
    records = frozen["records"]
    if set(records) != set(MODELS) or set(frozen["predictions"]) != set(MODELS):
        raise ValueError("treatments")
    if len({compare_key(r) for r in records.values()}) != 1:
        raise ValueError("unpaired")
    if not 0 <= frozen["seconds"] <= 60:
        raise ValueError("timeout")
    ids = {c["case_id"] for c in cases}
    for name, r in records.items():
        if (
            r["treatment"] != name
            or r["case_pack_hash"] != pack_pin
            or r["split_hash"] != cases_pin
            or r["study_plan_hash"] != digest(PLAN.read_bytes())
            or r["rubric_hash"] != digest(Path(__file__).read_bytes())
            or r["eligible"] != len(ids)
            or len(ids) != len(cases)
            or len(ids) != 1440
        ):
            raise ValueError("freeze mismatch")
        pred = frozen["predictions"][name]
        if (
            set(pred["scores"]) != ids
            or set(pred["thresholds"]) != {"0.001", "0.01"}
            or any(
                type(v) not in (float, int) or not 0 <= v <= 1
                for v in pred["scores"].values()
            )
            or any(
                type(t) not in (float, int) or not 0 <= t <= math.nextafter(1, math.inf)
                for t in pred["thresholds"].values()
            )
        ):
            raise ValueError("prediction coverage")
    return [vector(c)[-1] for c in cases]


def assess(frozen, cases, labels, cold):
    ids = [c["case_id"] for c in cases]
    cutoff = datetime(2031, 6, 1, tzinfo=UTC)
    if set(ids) != set(labels) or any(
        not (
            stamp(c["decision_time"]) + timedelta(days=30)
            == stamp(labels[c["case_id"]]["mature_at"])
            <= cutoff
        )
        for c in cases
    ):
        raise ValueError("label coverage or maturity")
    truth = np.array([labels[k]["truth"] for k in ids])
    if any(sum(truth == t) != 480 for t in ("unknown", "app", "benign")):
        raise ValueError("challenge design")
    known = truth != "unknown"
    y = truth[known] == "app"
    reports, calls = {}, {}
    for name, r in frozen["records"].items():
        pred = frozen["predictions"][name]
        p = np.array([pred["scores"][k] for k in ids])[known]
        metrics = quality(y, p, np.array(cold, dtype=bool)[known], pred["thresholds"])
        calls[name] = p[y] >= pred["thresholds"]["0.001"]
        results = dict(
            manifest_hash=digest(encoded(r).encode()),
            completed=len(ids),
            failures=0,
            partial=0,
            timed_out=0,
        )
        check_results(r, results)
        reports[name] = dict(
            results=results, metrics=metrics, thresholds=pred["thresholds"]
        )
    return dict(
        unknown=int(sum(~known)),
        reports=reports,
        paired=paired(calls["B0"], calls["B2"]),
        seconds=frozen["seconds"],
        cost_vnd=None,
        workload=compare_key(frozen["records"]["B0"]),
    )


def evaluate(
    directory, key, freeze, pin, output, models, models_pin, source_pin, commit
):
    frozen = decode(pinned(freeze, pin))
    raw = (directory / "cases.jsonl").read_bytes()
    cases = [decode(line) for line in raw.splitlines()]
    pack_pin = digest((directory / "manifest.json").read_bytes())
    cold = validate(frozen, cases, pack_pin, digest(raw))
    meta = decode(pinned(models / "manifest.json", models_pin))
    record = frozen["records"]["B0"]
    if (
        record["model"] != models_pin
        or record["commit"] != commit
        or record["dataset_hash"] != source_pin
        or meta["source_sha256"] != source_pin
        or meta["profile"] != "development-gaps-1m-v1"
        or meta["seed"] != 137
    ):
        raise ValueError("provenance mismatch")
    expected = score(
        models, meta, [c["case_id"] for c in cases], [vector(c) for c in cases]
    )
    if expected != frozen["predictions"]:
        raise ValueError("predictions differ")
    secret = key.read_bytes()
    if len(secret) != 32:
        raise ValueError("invalid key length")
    with output.open("xb") as stream:
        with (directory / ".opened").open("x", encoding="ascii") as ledger:
            ledger.write(pin)
        labels = pack.answers(directory, secret)
        report = assess(frozen, cases, labels, cold)
        stream.write(encoded(dict(freeze_sha256=pin, **report)).encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("directory", "key", "freeze", "output", "models"):
        parser.add_argument(arg, type=Path)
    for arg in ("pin", "models_pin", "source_pin", "commit"):
        parser.add_argument(arg)
    evaluate(**vars(parser.parse_args()))
