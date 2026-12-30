import json

import numpy as np
import pytest

from pipeline.risk.models import fit, predict


def sample(seed):
    rng = np.random.default_rng(seed)
    x = rng.integers(0, 20, (500, 11))
    x[:, 0] = (1 + x[:, 0]) * 500000
    x[:, 2] *= 1000000
    x[:, 5] %= 2
    x[:, 6:10] = np.eye(4)[rng.integers(4, size=len(x))]
    x[:, 10] = 0
    y = (x[:, 8] + (x[:, 0] > 5000000) + rng.normal(size=len(x)) > 2).astype(int)
    return x, y


@pytest.mark.parametrize("name", ["B0", "B1", "B2"])
def test_roundtrip(name):
    val = sample(2)
    data = sample(1), val, sample(3)
    model = fit(name, *data, 42)
    assert model == fit(name, *data, 42)
    p = predict(model, val[0])
    np.testing.assert_array_equal(
        p, predict(json.loads(json.dumps(model, allow_nan=False)), val[0])
    )
    assert np.all((p >= 0) & (p <= 1))
    for rate in ("0.001", "0.01"):
        assert np.mean(p[val[1] == 0] >= model["thresholds"][rate]) <= float(rate)


def test_ties_and_invalid_data():
    x, y = sample(1)
    x[:] = x[0]
    model = fit("B0", sample(2), (x, y), sample(3), 42)
    assert not (predict(model, x) >= model["thresholds"]["0.01"]).any()
    with pytest.raises(ValueError):
        fit("B1", sample(2), (x, np.zeros_like(y)), sample(3), 42)
    x[0, 6:10] = 1
    with pytest.raises(ValueError):
        predict(model, x)


def test_exported_tree_is_finite_and_reproducible():
    train = sample(1)
    model = fit("B2", train, sample(2), sample(3), 42)
    test_x = sample(4)[0]
    assert model["slope"] > 0
    assert len(model["trees"]) == 80
    probabilities = predict(model, test_x)
    assert np.isfinite(probabilities).all()
    assert model == fit("B2", train, sample(2), sample(3), 42)


def test_exported_tree_matches_core_candidate_contract():
    model = fit("B2", sample(1), sample(2), sample(3), 42)
    assert set(model["params"]) == {
        "deterministic",
        "force_col_wise",
        "lambda_l2",
        "learning_rate",
        "num_leaves",
        "num_threads",
        "objective",
        "seed",
        "verbosity",
    }
    assert len(model["trees"]) == 80

    def validate(node, split_indices, leaf_indices):
        if "leaf_value" in node:
            assert set(node) == {
                "leaf_index",
                "leaf_count",
                "leaf_value",
                "leaf_weight",
            }
            leaf_indices.add(node["leaf_index"])
            assert node["leaf_count"] > 0
            return
        assert set(node) == {
            "decision_type",
            "default_left",
            "internal_count",
            "internal_value",
            "internal_weight",
            "missing_type",
            "split_feature",
            "split_gain",
            "split_index",
            "threshold",
            "left_child",
            "right_child",
        }
        split_indices.add(node["split_index"])
        validate(node["left_child"], split_indices, leaf_indices)
        validate(node["right_child"], split_indices, leaf_indices)

    for tree in model["trees"]:
        splits, leaves = set(), set()
        validate(tree, splits, leaves)
        assert tree["split_index"] == 0
        assert splits == set(range(len(splits)))
        assert leaves == set(range(len(leaves)))


def test_rules_uncertainty_and_missing_history():
    model = fit("B0", sample(1), sample(2), sample(3), 42)
    x = np.tile([500000, 0, 0, 0, 0, 0, 1, 0, 0, 0, 1], (5, 1))
    x[1, 1:6] = [10, 30000000, 90, 4, 1]
    x[1:5, 6:10] = np.eye(4)
    match, same, close, no_match, unavailable = predict(model, x)
    assert same == match < unavailable < close < no_match


def test_calibration_cannot_reverse_rank():
    x, y = sample(3)
    model = fit("B0", sample(1), sample(2), (x, 1 - y), 42)
    assert model["calibration"] == "constant_prevalence"
    assert model["validation_ap"] == pytest.approx(sample(2)[1].mean())
    assert model["selection_ap"] > model["validation_ap"]
    np.testing.assert_allclose(predict(model, x), (1 - y).mean())


def test_boolean_is_not_a_model_version():
    model = fit("B0", sample(1), sample(2), sample(3), 42)
    with pytest.raises(ValueError, match="schema"):
        predict(model | {"schema": True}, sample(4)[0])
