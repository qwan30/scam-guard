"""Sandbox research scores only. Load artifacts only from the trusted registry.
Callers enforce chronological, disjoint, mature splits and live authorization.
Thresholds use inclusive comparisons and may exceed one to reject all ties.
"""

import numpy as np
from scipy.special import expit
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score

FEATURES = "amount_vnd sender_count_24h sender_vnd_24h recipient_count_24h pair_count_30d device_seen_30d payee_match payee_close payee_no_match payee_unavailable history_missing".split()


def _matrix(data):
    x = np.asarray(data)
    if (
        x.ndim != 2
        or x.shape[1] != len(FEATURES)
        or not len(x)
        or x.dtype.kind not in "iuf"
        or not np.isfinite(x).all()
        or (x < 0).any()
        or (x > 2**53 - 1).any()
        or (x != np.floor(x)).any()
        or (x[:, 0] == 0).any()
        or (x[:, 5:] > 1).any()
        or (x[:, 6:10].sum(axis=1) != 1).any()
    ):
        raise ValueError("expected integral VND, counts and one-hot payee")
    return x.astype(float)


def _split(data):
    x = _matrix(data[0])
    y = np.asarray(data[1])
    if y.shape != (len(x),) or not np.array_equal(np.unique(y), [0, 1]):
        raise ValueError("both mature label classes required")
    return x, y


def _rules(x):
    """Illustrative unapproved points. Missing history disables novelty checks."""
    (
        amount,
        count,
        total,
        recipients,
        pairs,
        seen,
        match,
        close,
        mismatch,
        unknown,
        missing,
    ) = x.T
    return (
        3 * mismatch
        + close
        + 0.5 * unknown
        - 0.5 * match
        + (amount >= 5_000_000)
        + (amount >= 20_000_000)
        + (1 - missing)
        * (
            1.5 * (pairs == 0)
            + (1 - seen)
            + (count >= 5)
            + (total >= 20_000_000)
            + (recipients >= 20) * (pairs == 0)
        )
    )


def _tree(node, x):
    if "leaf_value" in node:
        return np.full(len(x), node["leaf_value"])
    left = x[:, node["split_feature"]] <= node["threshold"]
    out = np.empty(len(x))
    for mask, child in ((left, "left_child"), (~left, "right_child")):
        if mask.any():
            out[mask] = _tree(node[child], x[mask])
    return out


def _export_tree(tree, node=0, scale=1.0, split_index=None, leaf_index=None):
    if split_index is None:
        split_index = [0]
    if leaf_index is None:
        leaf_index = [0]
    children_left = tree.children_left[node]
    if children_left == -1:
        index = leaf_index[0]
        leaf_index[0] += 1
        return {
            "leaf_index": index,
            "leaf_count": int(tree.n_node_samples[node]),
            "leaf_value": float(tree.value[node][0][0] * scale),
            "leaf_weight": float(tree.weighted_n_node_samples[node]),
        }
    index = split_index[0]
    split_index[0] += 1
    gain = float(tree.impurity[node] * tree.weighted_n_node_samples[node])
    return {
        "decision_type": "<=",
        "default_left": True,
        "internal_count": int(tree.n_node_samples[node]),
        "internal_value": float(tree.value[node][0][0]),
        "internal_weight": float(tree.weighted_n_node_samples[node]),
        "missing_type": "None",
        "split_feature": int(tree.feature[node]),
        "split_gain": max(0.0, gain),
        "split_index": index,
        "threshold": float(tree.threshold[node]),
        "left_child": _export_tree(tree, children_left, scale, split_index, leaf_index),
        "right_child": _export_tree(
            tree, tree.children_right[node], scale, split_index, leaf_index
        ),
    }


def _raw(model, x):
    if model["name"] == "B0":
        if model["rules"] != "sandbox-points-v1":
            raise ValueError("unknown rules version")
        return _rules(x)
    if model["name"] == "B1":
        z = (np.log1p(x) - model["mean"]) / model["scale"]
        return (z * model["weights"]).sum(axis=1) + model["bias"]
    if model["name"] == "B2":
        return sum(_tree(tree, x) for tree in model["trees"])
    raise ValueError("unknown candidate")


def predict(model, X):
    if (
        model["features"] != FEATURES
        or type(model.get("schema")) is not int
        or model["schema"] != 1
    ):
        raise ValueError("unexpected model schema")
    p = expit(model["slope"] * _raw(model, _matrix(X)) + model["offset"])
    if not np.isfinite(p).all():
        raise ValueError("invalid probabilities")
    return p


def _candidates(name, x, y, seed):
    if name == "B0":
        yield dict(name=name, rules="sandbox-points-v1")
    elif name == "B1":
        log = np.log1p(x)
        mean = log.mean(axis=0)
        scale = log.std(axis=0)
        scale[scale < 1e-10] = 1
        for c in (0.01, 0.1, 1.0, 10.0):
            reg = LogisticRegression(alpha=1 / c, max_iter=1000, random_state=seed).fit(
                (log - mean) / scale, y
            )
            yield dict(
                name=name,
                C=c,
                mean=mean.tolist(),
                scale=scale.tolist(),
                weights=reg.coef_[0].tolist(),
                bias=float(reg.intercept_[0]),
            )
    elif name == "B2":
        for leaves, l2 in ((7, 5), (15, 2), (31, 1)):
            estimator = GradientBoostingRegressor(
                n_estimators=80,
                learning_rate=0.05,
                max_leaf_nodes=leaves,
                min_samples_leaf=l2,
                random_state=seed,
            )
            estimator.fit(x, y)
            trees = []
            for index, tree in enumerate(estimator.estimators_):
                exported = _export_tree(tree[0].tree_, scale=estimator.learning_rate)
                if index == 0:
                    initial = float(estimator.init_.constant_[0][0])

                    def add_initial(node):
                        if "leaf_value" in node:
                            node["leaf_value"] += initial
                        else:
                            add_initial(node["left_child"])
                            add_initial(node["right_child"])

                    add_initial(exported)
                trees.append(exported)
            yield dict(
                name=name,
                params={
                    "deterministic": True,
                    "force_col_wise": True,
                    "lambda_l2": float(l2),
                    "learning_rate": estimator.learning_rate,
                    "num_leaves": leaves,
                    "num_threads": 1,
                    "objective": "binary",
                    "seed": seed,
                    "verbosity": -1,
                },
                trees=trees,
            )
    else:
        raise ValueError("unknown candidate")


def fit(name, train, validation, calibration, seed):
    x, y = _split(train)
    vx, vy = _split(validation)
    cx, cy = _split(calibration)
    best = -1
    for candidate in _candidates(name, x, y, seed):
        ap = float(average_precision_score(vy, _raw(candidate, vx)))
        if ap > best:
            model, best = candidate, ap
    scores = _raw(model, cx)
    platt = LogisticRegression(alpha=1.0, max_iter=1000, random_state=seed).fit(
        scores[:, None], cy
    )
    slope = float(platt.coef_[0, 0])
    # A reversed calibration cannot turn a known mismatch into protection.
    if slope <= 0 or np.ptp(scores) == 0:
        slope = 0.0
        offset = float(np.log(cy.mean() / (1 - cy.mean())))
    else:
        offset = float(platt.intercept_[0])
    model.update(
        schema=1,
        features=FEATURES.copy(),
        seed=seed,
        selection_ap=best,
        slope=slope,
        offset=offset,
        calibration="platt" if slope else "constant_prevalence",
    )
    exported = predict(model, vx)
    model["validation_ap"] = float(average_precision_score(vy, exported))
    negatives = np.sort(exported[vy == 0])[::-1]
    model["thresholds"] = {
        str(1 / divisor): float(
            np.nextafter(negatives[len(negatives) // divisor], np.inf)
        )
        for divisor in (1000, 100)
    }
    return model
