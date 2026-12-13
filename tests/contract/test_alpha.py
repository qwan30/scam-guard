import copy
import json
import random
from pathlib import Path

import jsonschema
import pytest
import yaml

from alpha import machine, events, security, lab, inventory


def test_matrix():
    rows = machine.registry()
    assert len(rows) >= 154
    for case in machine.matrix(rows):
        cmd, origin, expected = case
        row = rows[cmd]
        facts = machine.valid_facts(row)
        assert machine.apply(row, origin, facts) == expected, case
        if expected != "STATE_CONFLICT":
            for field in machine.requirements(row):
                assert machine.apply(row, origin, facts | {field: False}) == "GUARD_REJECTED", (case, field)
            assert machine.apply(row, origin, facts | {"version": False}) == "VERSION_CONFLICT"
            assert machine.apply(row, origin, facts | {"actor": "UNKNOWN"}) == "FORBIDDEN"


def test_canonical_seed_and_k2_k3():
    rows = machine.registry()
    machine.validate(rows)
    assert rows["transfer_intent.bind_evidence"]["guard"] == "G10"
    assert rows["transfer_intent.revoke_evidence"]["guard"] == "G11"
    assert rows["model.canary"]["from"] == ["APPROVED"]
    approval = rows["model.approve"]
    for key in ("distinct_approver", "checksum_match"):
        assert machine.apply(approval, "SHADOW", machine.valid_facts(approval) | {key: False}) == "GUARD_REJECTED"
    for origin in ("POSTED", "CANCELLED", "DENIED", "EXPIRED"):
        assert all(origin not in row["from"] for row in rows.values() if row["aggregate"] == "transfer_intent")
    bad = copy.deepcopy(rows)
    del bad["model.approve"]
    with pytest.raises(ValueError):
        machine.validate(bad)


def test_exhaustive_bindings():
    rows = machine.registry()
    bindings = machine.adapters(rows)
    machine.check_bindings(rows, bindings)
    for kind in ("http", "internal"):
        broken = copy.deepcopy(bindings)
        broken[kind].pop(next(iter(broken[kind])))
        with pytest.raises(ValueError):
            machine.check_bindings(rows, broken)


def test_random_walks():
    rows = machine.registry()
    for seed in range(50):
        rng = random.Random(seed)
        for agg in {r["aggregate"] for r in rows.values()}:
            choices = [r for r in rows.values() if r["aggregate"] == agg]
            state = "-"
            for _ in range(40):
                row = rng.choice(choices)
                result = machine.apply(row, state, machine.valid_facts(row))
                if state in row["from"]:
                    state = state if row["to"] == "=" else row["to"]
                    assert result == state, (seed, agg)
                else:
                    assert result == "STATE_CONFLICT", (seed, agg)


def test_ledger_interleavings():
    machine.race_suite()


def test_event_roundtrip_and_order():
    events.exercise()


def test_cross_store_denials_and_restore():
    security.exercise()


def test_manifest_comparability():
    lab.exercise()


def test_drift_and_duplicate(tmp_path):
    inventory.check()
    with pytest.raises(ValueError):
        inventory.specs([Path("SPEC.md"), tmp_path / "spec.md"])
    changed = inventory.index()
    changed["spec_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        inventory.check(changed)
