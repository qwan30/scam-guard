from datetime import datetime, timedelta, timezone

import pytest
from alpha import transfer, security, machine, host


def test_shadow_uses_identical_traffic_without_host_effects():
    batch = host.traffic()
    baseline = host.replay(batch, False)
    shadow = host.replay(batch, True)
    assert baseline["traffic_sha256"] == shadow["traffic_sha256"]
    assert len(baseline["rows"]) == len(shadow["rows"]) == 6
    for original, result in zip(baseline["rows"], shadow["rows"], strict=True):
        assert original == {k: result[k] for k in ("host_intent_ref", "result")}
        assert result["unverified_feedback"]["result"] == original["result"]
    assert {r["advisory"]["action"] for r in shadow["rows"]} == {
        "ALLOW",
        "WARN",
        "HOLD",
        "DENY",
        "STEP_UP",
        None,
    }
    assert (
        host.replay(batch[:-1], False)["traffic_sha256"] != baseline["traffic_sha256"]
    )


def test_host_scope():
    caller = dict(
        tenant="a", client="host", role="PARTNER", scopes=["assess"], active=True
    )
    resource = dict(tenant="a", client="host")
    assert security.host_access(caller, resource, "assess")
    for k in ("tenant", "client", "role", "active"):
        assert not security.host_access(caller | {k: "other"}, resource, "assess")
    for scope in ("feedback", "risk.evaluate", "confirm"):
        assert not security.host_access(caller, resource, scope)


def test_deletion_exception_metadata_is_safe():
    import json
    from pathlib import Path
    import yaml
    import jsonschema

    doc = yaml.safe_load(Path("contracts/openapi/openapi.yaml").read_bytes())
    schema = doc["components"]["schemas"]["Deletion"]
    actor = dict(tenant="a", principal="me", active=True)
    record = actor | dict(
        id="req",
        version=1,
        status="BLOCKED",
        updated_at="2026-12-01T08:00:00Z",
        eligible_completion_at=None,
        reason="secret",
        exception_ref="secret",
    )
    receipt = security.receipt(actor, record)
    jsonschema.validate(receipt, schema)
    assert receipt["exception_code"] == "REVIEW_REQUIRED"
    assert "secret" not in json.dumps(receipt)
    assert security.receipt(actor | {"tenant": "b"}, record) is None


def test_rollbacks_need_independent_approval_for_the_exact_digest():
    registry = machine.registry()
    old, candidate = ("v1", "a" * 64), ("v2", "b" * 64)
    approvals = {old, candidate}
    activate = registry["model.activate"]
    facts = machine.valid_facts(activate)
    latest = machine.activate(activate, "CANARY", facts, (old, 4), candidate, approvals)
    rollback = registry["model.rollback"]
    assert machine.activate(
        rollback, "ACTIVE", facts, latest, old, approvals, {old}
    ) == (old, 6)
    altered = ("v1", "c" * 64)
    with pytest.raises(ValueError, match="GUARD_REJECTED"):
        machine.activate(
            rollback, "ACTIVE", facts, latest, altered, approvals, {altered}
        )
    with pytest.raises(ValueError, match="prior version"):
        machine.activate(rollback, "ACTIVE", facts, latest, old, approvals)
    with pytest.raises(ValueError):
        machine.activate(activate, "SHADOW", facts, (old, 4), candidate, approvals)


def test_failure_injection():
    assert transfer.evaluation("DENY", None, True, True) == (
        200,
        ("OK", "DENY"),
        "DENIED",
    )
    assert transfer.evaluation(None, "STEP_UP", True, True) == (
        200,
        ("DEGRADED", "STEP_UP"),
        "STEP_UP_PENDING",
    )
    assert transfer.evaluation(None, None, True, True) == (
        200,
        ("UNAVAILABLE", None),
        "RETRY_REQUIRED",
    )
    assert transfer.evaluation(None, "ALLOW", False, True) == (
        200,
        ("RETRY_REQUIRED", None),
        "RETRY_REQUIRED",
    )
    for fallback in ("ALLOW", None):
        assert transfer.evaluation(None, fallback, True, False) == (
            503,
            None,
            "GET_BEFORE_RETRY",
        )


def test_warn_ack_never_posts_or_overrides_current_scope():
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    warning = transfer.Warning(
        "a", "owner", "d", "hash", 2, "nonce", now + timedelta(minutes=2)
    )
    principal = ("a", "owner")
    current = ("hash", 2, "d", "WARN_PENDING")
    request = dict(decision_id="d", intent_version=2, nonce="nonce", acknowledged=True)
    for change in (
        dict(intent_version=1),
        dict(nonce="wrong"),
        dict(acknowledged=False),
        dict(decision_id="other"),
    ):
        assert warning.acknowledge(
            principal, current, request | change, now, "one"
        ) == (warning, "CONTROL_INCOMPLETE")
    for changed, when in [(("new", *current[1:]), now), (current, warning.expires)]:
        assert warning.acknowledge(principal, changed, request, when, "one") == (
            warning,
            "REEVALUATION_REQUIRED",
        )
    done, receipt = warning.acknowledge(principal, current, request, now, "one")
    assert done.state == "WARN_PENDING" and receipt == "ack-d"
    assert done.acknowledge(principal, current, request, now, "one") == (done, receipt)
    assert done.acknowledge(principal, current, request, now, "two") == (
        done,
        "CONTROL_INCOMPLETE",
    )
    assert done.acknowledge(principal, current, request, now, "one", False) == (
        done,
        "RESOURCE_NOT_FOUND",
    )
    row = machine.registry()["transfer_intent.confirm_and_post"]
    for fact in ("confirmed", "nonce", "controls"):
        assert (
            machine.apply(row, done.state, machine.valid_facts(row) | {fact: False})
            == "GUARD_REJECTED"
        )


def test_independent_journal_fences_restored_and_cached_content():
    original = dict(
        tenant="a", scope="case", purpose="investigate", id="same", epoch=2, revision=1
    )
    backup = [original, original | {"tenant": "b"}]
    journal = {("a", "same", 1)}
    for plane in ("objects", "redis", "retrieval", "checkpoint", "neo4j"):
        for restored in backup:
            job = restored | dict(role="SERVICE_IDENTITY", capability=(plane, "read"))
            assert security.access(plane, "read", job, restored, set())
            assert security.access(plane, "read", job, restored, journal) == (
                restored["tenant"] == "b"
            )
            assert not security.access(
                plane, "read", job, restored | {"epoch": 3}, set()
            )
