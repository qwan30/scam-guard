import numpy as np
import pytest

from research.diagnostics import feature_summary, operating_point, ranking


def test_first_positive_requires_entire_tie():
    y = np.array([0, 0, 1, 1, 0])
    scores = np.array([9, 7, 7, 7, 2])
    result = ranking(y, scores)
    assert result["first_positive"] == {"above": 1, "tied_fp": 1, "tied_tp": 2}
    assert result["distinct"] == 3
    assert result["ap"] == pytest.approx(0.5)


def test_inclusive_cut_discards_negative_tie_over_budget():
    y = np.array([0] * 100 + [1])
    p = np.array([0.5] * 2 + [0.1] * 98 + [0.5])
    point = operating_point(y, p, np.nextafter(0.5, np.inf), "0.01")
    assert point["budget"] == 1
    assert point["fp"] == point["tp"] == 0
    assert point["excluded_tied_fp"] == 2
    assert point["excluded_tied_tp"] == 1


def test_constant_column_and_negative_direction():
    y = np.array([1, 0, 0])
    constant = feature_summary(y, np.ones(3))
    assert constant["distinct"] == 1
    assert constant["auc"] == 0.5
    signal = feature_summary(y, np.array([0, 1, 2]))
    assert signal["auc"] == 0
    assert signal["positive_mean"] == 0
    assert signal["negative_mean"] == 1.5
