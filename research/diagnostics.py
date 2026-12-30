"""Report aggregate diagnostics for pinned development data only."""

import argparse
from decimal import Decimal
import json
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

from pipeline.risk.development import WINDOWS, prepare
from pipeline.risk.models import FEATURES, _raw, fit, predict


def ranking(y, scores):
    first = scores[y == 1].max()
    return {
        "ap": float(average_precision_score(y, scores)),
        "auc": float(roc_auc_score(y, scores)),
        "distinct": len(np.unique(scores)),
        "first_positive": {
            "above": int((scores > first).sum()),
            "tied_fp": int(((scores == first) & (y == 0)).sum()),
            "tied_tp": int(((scores == first) & (y == 1)).sum()),
        },
    }


def operating_point(y, p, threshold, rate):
    negatives = p[y == 0]
    positives = p[y == 1]
    budget = int(Decimal(rate) * len(negatives))
    boundary = np.sort(negatives)[::-1][budget]
    return {
        "budget": budget,
        "threshold": float(threshold),
        "excluded_tied_fp": int((negatives == boundary).sum()),
        "excluded_tied_tp": int((positives == boundary).sum()),
        "fp": int((negatives >= threshold).sum()),
        "tp": int((positives >= threshold).sum()),
    }


def feature_summary(y, column):
    return {
        "distinct": len(np.unique(column)),
        "auc": float(roc_auc_score(y, column)),
        "negative_mean": float(column[y == 0].mean()),
        "positive_mean": float(column[y == 1].mean()),
    }


def diagnose(root, pin, seed):
    data, excluded = prepare(root, pin)
    _, (x, y), (_, cy) = data
    models = {}
    for name in ("B0", "B1", "B2"):
        model = fit(name, *data, seed)
        p = predict(model, x)
        models[name] = {
            "raw": ranking(y, _raw(model, x.astype(float))),
            "exported": ranking(y, p),
            "calibration": model["calibration"],
            "slope": model["slope"],
            "min": float(p.min()),
            "max": float(p.max()),
            "brier": float(np.mean((p - y) ** 2)),
            "thresholds": {
                rate: operating_point(y, p, threshold, rate)
                for rate, threshold in model["thresholds"].items()
            },
        }
    return {
        "source_sha256": pin,
        "model_seed": seed,
        "excluded": excluded,
        "splits": {
            split: {
                "eligible": len(labels),
                "positive": int(labels.sum()),
                "features": {
                    feature: feature_summary(labels, column)
                    for feature, column in zip(FEATURES, matrix.T, strict=True)
                },
            }
            for split, (matrix, labels) in zip(WINDOWS, data, strict=True)
        },
        "validation_prevalence": float(y.mean()),
<<<<<<< HEAD
        "validation_brier_at_calibration_prevalence": float(
            np.mean((cy.mean() - y) ** 2)
        ),
=======
        "validation_brier_at_calibration_prevalence": float(np.mean((cy.mean() - y) ** 2)),
>>>>>>> codex/v52-diagnose
        "validation_models": models,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("pin")
    parser.add_argument("--seed", type=int, default=137)
    print(json.dumps(diagnose(**vars(parser.parse_args())), allow_nan=False, indent=2))
