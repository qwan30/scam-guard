from argparse import Namespace
from copy import deepcopy
import json

import numpy as np
import pytest

from alpha import encoded
from research import assessment as a
from research import challenge as c
from research.heldout import pack


def test_projection_and_threshold():
    case = dict(
        decision_time="2031-03-01T00:00:00Z",
        recipient_id="r",
        amount_vnd=12,
        history=[],
    )
    assert c.vector(case) == [12, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1]
    h = dict(
        recipient_id="r",
        event_time="2031-02-26T00:00:00Z",
        available_at="2031-03-01T00:00:01Z",
    )
    case["history"] = [h]
    with pytest.raises(ValueError, match="history"):
        c.vector(case)
    h["available_at"] = h["event_time"]
    assert c.vector(case)[4:] == [1, 0, 0, 0, 0, 1, 0]
    s = a.summary(np.array([True, False]), np.array([0.25, 0.25]), 0.25)
    assert s["tp"] == s["fp"] == 1
    pair = a.paired(np.array([False, True, False]), np.array([True, False, True]))
    assert (
        pair["gain"] == 2
        and pair["loss"] == 1
        and pair["ci"][0] < 1 / 3 < pair["ci"][1]
    )


def test_synthetic_custody(tmp_path):
    key = tmp_path / "key"
    key.write_bytes(b"t" * 32)
    directory = tmp_path / "test"
    pack.publish(directory, key.read_bytes())
    raw = (directory / "cases.jsonl").read_bytes()
    cases = [json.loads(row) for row in raw.splitlines()]
    args = Namespace(
        models_pin="c" * 64,
        pack_pin=c.digest((directory / "manifest.json").read_bytes()),
        cases_pin=c.digest(raw),
    )
    shared = c.workload(
        args, "d" * 64, dict(cpu="test", cpu_cores=1, disk="test", ram_mb=1000)
    )
    records = {m: dict(shared, treatment=m) for m in c.MODELS}
    pred = dict(
        scores={r["case_id"]: 0.1 for r in cases},
        thresholds={"0.001": 0.2, "0.01": 0.15},
    )
    frozen = dict(
        records=records, seconds=1, predictions={m: deepcopy(pred) for m in c.MODELS}
    )
    path = tmp_path / "freeze"
    out = tmp_path / "report"

    def run():
        data = encoded(frozen).encode()
        path.write_bytes(data)
        a.evaluate(directory, key, path, c.digest(data), out)

    records["B0"]["cpu"] = "changed"
    with pytest.raises(ValueError, match="unpaired"):
        run()
    records["B0"]["cpu"] = "test"
    frozen["predictions"]["B1"]["scores"].popitem()
    with pytest.raises(ValueError, match="coverage"):
        run()
    frozen["predictions"]["B1"] = pred
    with pytest.raises(ValueError, match="digest mismatch"):
        a.evaluate(directory, key, path, "0" * 64, out)
    run()
    report = json.loads(out.read_bytes())
    assert report["unknown"] == 480 and report["paired"]["n"] == 480
    assert report["reports"]["B2"]["metrics"]["points"]["0.001"]["all"]["tp"] == 0
    assert report["reports"]["B0"]["results"]["completed"] == 1440
    assert report["cost_vnd"] is None
    with pytest.raises(FileExistsError):
        run()
