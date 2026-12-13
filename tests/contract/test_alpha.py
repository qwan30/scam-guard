import copy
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
                assert (
                    machine.apply(row, origin, facts | {field: False})
                    == "GUARD_REJECTED"
                ), (case, field)
            assert (
                machine.apply(row, origin, facts | {"version": False})
                == "VERSION_CONFLICT"
            )
            assert (
                machine.apply(row, origin, facts | {"actor": "UNKNOWN"}) == "FORBIDDEN"
            )


def test_canonical_seed_and_k2_k3():
    rows = machine.registry()
    machine.validate(rows)
    assert rows["transfer_intent.bind_evidence"]["guard"] == "G10"
    assert rows["transfer_intent.revoke_evidence"]["guard"] == "G11"
    assert rows["model.canary"]["from"] == ["APPROVED"]
    approval = rows["model.approve"]
    for key in ("distinct_approver", "checksum_match"):
        assert (
            machine.apply(
                approval, "SHADOW", machine.valid_facts(approval) | {key: False}
            )
            == "GUARD_REJECTED"
        )
    for origin in ("POSTED", "CANCELLED", "DENIED", "EXPIRED"):
        assert all(
            origin not in row["from"]
            for row in rows.values()
            if row["aggregate"] == "transfer_intent"
        )
    bad = copy.deepcopy(rows)
    del bad["model.approve"]
    with pytest.raises(ValueError):
        machine.validate(bad)


def test_exhaustive_bindings():
    rows = machine.registry()
    bindings = machine.adapters(rows)
    machine.check_bindings(rows, bindings)
    doc = yaml.safe_load(Path("contracts/openapi/openapi.yaml").read_bytes())
    del doc["paths"]["/transfers"]["post"]
    with pytest.raises(ValueError, match="inventory"):
        machine.adapters(rows, doc)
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
                    state = machine.destination(row, state)
                    assert result == state, (seed, agg)
                else:
                    assert result == "STATE_CONFLICT", (seed, agg)


def test_ledger_interleavings():
    machine.race_suite()


def test_event_roundtrip_and_order():
    events.exercise()
    first = events.fixture("account.ledger.changed.v1")
    with pytest.raises(jsonschema.ValidationError):
        events.project([first | {"schema_version": 99}])
    with pytest.raises(ValueError):
        events.project(
            [first, first | {"payload": first["payload"] | {"net_delta_minor": -11}}]
        )
    second = first | {
        "event_id": "second",
        "aggregate_version": 2,
        "payload": first["payload"]
        | {"account_posting_seq": 2, "posting_id": "post_2"},
    }
    with pytest.raises(ValueError):
        events.project(
            [
                second,
                first,
                second | {"payload": second["payload"] | {"net_delta_minor": -10000}},
            ]
        )


def test_rebinding_and_deletion():
    rows = machine.registry()
    for command in ("bind_evidence", "revoke_evidence"):
        row = rows["transfer_intent." + command]
        facts = machine.valid_facts(row)
        for state in ("ALLOW_READY", "WARN_PENDING", "STEP_UP_PENDING", "EVALUATING"):
            assert machine.apply(row, state, facts) == "RETRY_REQUIRED"
        assert machine.apply(row, "HELD", facts) == "HELD"
        assert machine.apply(row, "HELD", facts | {"owner": False}) == "GUARD_REJECTED"
        assert {
            "increment_intent_version",
            "invalidate_grant",
            "preserve_hold_deadline",
        } <= set(row["effects"])
        assert ("request_deletion" in row["effects"]) == (command == "revoke_evidence")
    row = rows["deletion_request.online_complete"]
    assert (
        machine.apply(
            row, "VERIFYING", machine.valid_facts(row) | {"online_verified": False}
        )
        == "GUARD_REJECTED"
    )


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
