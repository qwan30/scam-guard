import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "contracts/benchmark/cost.csv"
FIELDS = (
    "price_date currency profile eligible reviewed correct cpu gpu tokens storage "
    "stream network analyst reviewer support integration maintenance friction "
    "failed_cost_included unallocated institution_loss_share"
).split()


def unit_costs(attempt_costs, other_cost, eligible, reviewed, correct):
    costs = [other_cost, *attempt_costs]
    if not attempt_costs or any(x is None for x in costs):
        total = None
    else:
        total = sum(costs)
    return {
        "total_vnd": total,
<<<<<<< HEAD
        "per_1k_vnd": total * 1000 / eligible
        if eligible and total is not None
        else None,
=======
        "per_1k_vnd": total * 1000 / eligible if eligible and total is not None else None,
>>>>>>> codex/v52-value
        "per_review_vnd": total / reviewed if reviewed and total is not None else None,
        "per_correct_vnd": total / correct if correct and total is not None else None,
    }


<<<<<<< HEAD
def monthly(
    fraud, coverage, recall, stop, retry, loss_m, share, compute=1, reviews=300
):
=======
def monthly(fraud, coverage, recall, stop, retry, loss_m, share, compute=1, reviews=300):
>>>>>>> codex/v52-value
    detected = fraud * 0.5 * coverage * recall
    avoided = detected * stop * (1 - retry)
    gross = avoided * loss_m * 1_000_000
    buyer = gross * share
    # Split the plan's bundled 3M processing budget into illustrative attempt pools.
    attempts = {"successful": 2_700_000 * compute, "failed": 300_000 * compute}
    other = {
        "integration_maintenance": 4_000_000,
        "review": reviews * 15_000,
        "support": 100 * 12_000,
        "friction": 90 * 10_000,
    }
    correct = reviews * 8 // 10
<<<<<<< HEAD
    units = unit_costs(
        list(attempts.values()), sum(other.values()), 1_000_000, reviews, correct
    )
    total = units["total_vnd"]
    return {
        "inputs": dict(
            fraud=fraud,
            coverage=coverage,
            recall_given_context=recall,
            stop=stop,
            retry=retry,
            loss_m=loss_m,
            share=share,
            compute=compute,
            reviews=reviews,
            correct=correct,
        ),
=======
    units = unit_costs(list(attempts.values()), sum(other.values()), 1_000_000, reviews, correct)
    total = units["total_vnd"]
    return {
        "inputs": dict(fraud=fraud, coverage=coverage, recall_given_context=recall,
                       stop=stop, retry=retry, loss_m=loss_m, share=share,
                       compute=compute, reviews=reviews, correct=correct),
>>>>>>> codex/v52-value
        "attempt_pools_vnd": attempts,
        "other_vnd": other,
        **units,
        "detected": detected,
        "avoided": avoided,
        "gross_vnd": gross,
        "buyer_vnd": buyer,
        "net_vnd": buyer - total,
        "break_even_share": total / gross if gross else None,
        "break_even_coverage": total * coverage / buyer if buyer else None,
        "break_even_extra_hours": max(0, total - buyer) / 150_000,
    }


def capacity(rps, minutes=6):
    alerts = rps * 3600 * (0.0001 * 0.8 + 0.9999 * 0.001)
    demand = alerts * 0.1
    rate = 60 * 0.8 / minutes
<<<<<<< HEAD
    return dict(
        rps=rps,
        minutes=minutes,
        alerts_hour=alerts,
        reviews_hour=demand,
        minimum_staff=math.ceil(demand / rate),
        backlog_growth_hour=max(0, demand - 4 * rate),
        max_routing=min(1, 4 * rate / alerts),
    )
=======
    return dict(rps=rps, minutes=minutes, alerts_hour=alerts, reviews_hour=demand,
                minimum_staff=math.ceil(demand / rate),
                backlog_growth_hour=max(0, demand - 4 * rate),
                max_routing=min(1, 4 * rate / alerts))
>>>>>>> codex/v52-value


def report():
    with LEDGER.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)
        if next(reader, None) != FIELDS or next(reader, None) is not None:
<<<<<<< HEAD
            raise ValueError(
                "cost contract changed or populated; reconcile before rerun"
            )
    base = (500, 0.1, 0.6, 0.5, 0.2, 5, 0.2)
=======
            raise ValueError("cost contract changed or populated; reconcile before rerun")
    base = (500, .1, .6, .5, .2, 5, .2)
>>>>>>> codex/v52-value
    return {
        "status": "PROXY_ONLY",
        "measured": {"ledger_rows": 0, "cost_vnd": None, "human_completion": None},
        "monthly_assumptions": {
<<<<<<< HEAD
            "low": monthly(100, 0.05, 0.4, 0.25, 0.2, 3, 0.1),
            "base": monthly(*base),
            "high": monthly(1000, 0.2, 0.6, 0.6, 0.1, 8, 0.3),
            "half_compute": monthly(*base, compute=0.5),
=======
            "low": monthly(100, .05, .4, .25, .2, 3, .1),
            "base": monthly(*base),
            "high": monthly(1000, .2, .6, .6, .1, 8, .3),
            "half_compute": monthly(*base, compute=.5),
>>>>>>> codex/v52-value
            "double_compute": monthly(*base, compute=2),
            "half_reviews": monthly(*base, reviews=150),
            "double_reviews": monthly(*base, reviews=600),
        },
<<<<<<< HEAD
        "capacity_assumptions": [
            capacity(100),
            capacity(200),
            capacity(400),
            capacity(200, 12),
        ],
        "completion_assumptions": [
            dict(
                assigned_legitimate=10000,
                baseline_completed=9500,
                candidate_completed=n,
                change_pp=(n - 9500) / 100,
                margin_breached=n <= 9400,
            )
=======
        "capacity_assumptions": [capacity(100), capacity(200), capacity(400), capacity(200, 12)],
        "completion_assumptions": [
            dict(assigned_legitimate=10000, baseline_completed=9500, candidate_completed=n,
                 change_pp=(n - 9500) / 100, margin_breached=n <= 9400)
>>>>>>> codex/v52-value
            for n in (9490, 9400, 9300)
        ],
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True, allow_nan=False))
