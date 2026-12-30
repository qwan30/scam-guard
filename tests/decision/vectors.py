"""Shared positive/negative fixtures. All negative domain mutations are re-signed."""
from hashlib import sha256

import rfc8785


def digest(data):
    return sha256(rfc8785.dumps(data)).hexdigest()


START = "2026-12-01T08:00:00Z"
END = "2026-12-01T08:02:00Z"
LATE = "2026-12-01T08:05:00Z"
FACTS = dict(tenant_id="demo", intent_id="tr_demo_1", intent_version=1, payer_account_id="a",
             recipient_id="b", amount_minor=1500000, currency="VND", destination_owner_epoch=2,
             evidence_revisions=[dict(id="ev", revision=4)])
EPOCHS = [dict(resource_type="ACCOUNT", resource_id="b", epoch=2),
          dict(resource_type="EVIDENCE", resource_id="ev", epoch=4)]
ASSESSMENT = dict(task="APP", score=0.125, score_type="PROBABILITY", calibration_version="v1",
                  coverage=0.75, uncertainty=0.25, quality_flags=[], feature_snapshot_id="feat",
                  reason_instances=[dict(reason_instance_id="r", reason_code="RECIPIENT",
                                         kind="FACT", source_ref="ev")])
SCOPE = dict(intent_hash=digest(FACTS), intent_version=1, reason_instance_ids=["r"],
             review_request_id="rev", review_grant_id=None, expires_at=END)
CONTROL = dict(type="NORMAL_CONFIRM", challenge_id=None, reason_instance_ids=["r"], waivable_reason_ids=[],
               expires_at=END, completion_condition="CONFIRMED")
WARN = dict(CONTROL, type="WARN_ACK", completion_condition="ACKNOWLEDGED")
CHALLENGE = dict(CONTROL, type="IDENTITY_CHALLENGE", challenge_id="ch", completion_condition="AUTHENTICATED")
BASE = dict(schema_version=1, tenant_id="demo", decision_id="dec_demo_1", intent_id="tr_demo_1",
            intent_version=1, intent_hash=digest(FACTS), action="ALLOW", operational_status="OK",
            risk_assessment=ASSESSMENT, feature_snapshot_id="feat", model_version="model-1",
            policy_version="p", fallback_rule_id=None, reason_instance_ids=["r"], required_controls=[CONTROL],
            review_scope=None, authority_epochs=EPOCHS, evaluated_at=START, expires_at=END,
            allowed_next_actions=["CONFIRM", "CANCEL"], supersedes=None)
CONTEXT = dict(facts=FACTS, now=START, deadline=LATE, decision="dec_demo_1", policy="p", fallback="back",
               epochs=EPOCHS, reasons=["r"], deny_supported=True, snapshot="feat", model="model-1",
               source="ev", scope=SCOPE, prior=None, challenge="ch")
DENY = dict(action="DENY", required_controls=[], allowed_next_actions=["STATUS"])
HOLD = dict(DENY, action="HOLD", review_scope=SCOPE)
STEP = dict(action="STEP_UP", required_controls=[CONTROL, CHALLENGE], allowed_next_actions=["STEP_UP"])
RETRY = dict(operational_status="RETRY_REQUIRED", action=None, required_controls=[], authority_epochs=[],
             expires_at=None, policy_version=None, allowed_next_actions=["RETRY", "CANCEL", "STATUS"],
             risk_assessment=None, model_version=None, feature_snapshot_id=None)
FALLBACK = dict(operational_status="DEGRADED", fallback_rule_id="back")


def decisions():
    def case(name, changes=None, context=None, *, accept=False, shape=True, omit=None):
        e = BASE | (changes or {})
        if omit:
            del e[omit]
        e["decision_envelope_hash"] = "0" * 64 if name == "bad-digest" else digest(e)
        return dict(name=name, envelope=e, context=CONTEXT | (context or {}), shape=shape, accept=accept)

    for name, changes in {
        "allow": {}, "step": STEP, "hold": HOLD, "deny": DENY, "degraded": FALLBACK, "retry": RETRY,
        "warn": dict(action="WARN", required_controls=[CONTROL, WARN], allowed_next_actions=["CONFIRM_WARNING"]),
        "unavailable": dict(RETRY, operational_status="UNAVAILABLE"),
        "no-score": dict(risk_assessment=dict(ASSESSMENT, score_type="NONE", score=None, calibration_version=None)),
    }.items():
        yield case(name, changes, accept=True)
    yield case("omitted-action", RETRY, shape=False, omit="action")
    for name, changes in {
        "retry-allow": dict(RETRY, action="ALLOW"), "unknown": dict(action="SAFE"),
        "unsupported": dict(schema_version=2), "null-expiry": dict(expires_at=None),
        "no-control": dict(required_controls=[]), "missing-ack": dict(action="WARN"),
        "missing-challenge": dict(action="STEP_UP"), "unbounded": dict(operational_status="DEGRADED"),
        "extra-fallback": dict(fallback_rule_id="back"), "no-policy": dict(policy_version=None),
        "retry-confirm": dict(RETRY, allowed_next_actions=["CONFIRM"]), "unscoped": dict(HOLD, review_scope=None),
        "duplicate-reasons": dict(reason_instance_ids=["r", "r"]),
        "none-score": dict(risk_assessment=dict(ASSESSMENT, score_type="NONE")),
        "uncalibrated": dict(risk_assessment=dict(ASSESSMENT, calibration_version=None)),
        "bad-probability": dict(risk_assessment=dict(ASSESSMENT, score=1.5)),
        "undeclared": dict(state_version=2),
    }.items():
        yield case(name, changes, shape=False)
    for name, changes in {
        "bad-digest": {}, "bad-intent": dict(intent_hash="0"*64), "unsorted": dict(authority_epochs=EPOCHS[::-1]),
        "stale-epoch": dict(authority_epochs=[EPOCHS[0], dict(EPOCHS[1], epoch=3)]),
        "missing-epoch": dict(authority_epochs=EPOCHS[:1]), "invalid-reason": dict(reason_instance_ids=["x"]),
        "bad-snapshot": dict(risk_assessment=dict(ASSESSMENT, feature_snapshot_id="other")),
        "bad-control-ref": dict(required_controls=[dict(CONTROL, reason_instance_ids=["other"])]),
        "cross-tenant": dict(tenant_id="other"), "unapproved": dict(FALLBACK, fallback_rule_id="other"),
        "bad-grant": dict(HOLD, review_scope=dict(SCOPE, review_grant_id="forged")),
        "stale-prior": dict(supersedes="other"), "expired-control": dict(required_controls=[dict(CONTROL, expires_at=START)]),
    }.items():
        yield case(name, changes)
    yield case("missing-support", DENY, dict(deny_supported=False))
    yield case("expired", context=dict(now=END))
    yield case("past-deadline", context=dict(deadline=START))
    yield case("source-deleted", context=dict(source=None))
    yield case("superseded", context=dict(decision="new"))
    for amount in (0, 1.5, 9007199254740992):
        facts = dict(FACTS, amount_minor=amount)
        yield case(f"money-{amount}", dict(intent_hash=digest(facts) if amount < 2**53 else digest(FACTS)),
                   context=dict(facts=facts))


def projections(http):
    notice = dict(title="Kiem tra lai truoc khi chuyen tien", message_key="VERIFY_RECIPIENT_INDEPENDENTLY",
                  recommended_next_steps=["CANCEL", "VERIFY_INDEPENDENTLY"])
    consumer = dict(transfer_id=BASE["intent_id"], state="WARN_PENDING", decision_id=BASE["decision_id"],
                    state_version=3, intent_version=1, operational_status="OK", action="WARN", user_notice=notice,
                    expires_at=END, allowed_actions=["CONFIRM_WARNING", "CANCEL", "REEVALUATE"])
    partner = dict(assessment_id="as", operational_status="OK", action="WARN", expires_at=END,
                   reason_categories=["PAYEE"])
    advisory = {k: BASE[k] for k in ("schema_version", "tenant_id", "intent_id", "intent_version", "intent_hash",
                                     "risk_assessment", "policy_version", "model_version")}
    leaks = [dict(score=1), dict(threshold=1), dict(raw_graph=[]), dict(shap=[]), dict(rule="internal")]
    for kind, valid, invalid in [
        ("consumer-decision", consumer, [*leaks, dict(user_notice=dict(notice, score=1))]),
        ("partner-decision", partner, [*leaks, dict(authorization_id="grant")]),
        ("risk-advisory", dict(advisory, advisory_action="ALLOW"), [dict(action="ALLOW"), dict(authorization=True)]),
        ("problem-details", http["problem"], http["invalid_problem_changes"]),
    ]:
        for delta in [{}, *invalid]:
            yield dict(schema=kind, payload=valid | delta, accept=not delta)


def replays():
    request = dict(schema_version=1, target="/api/v1/transfers/tr_demo_1/confirm", query={},
                   body=dict(decision_id="dec_demo_1", ack_ref="ack"), expected_version=3)
    for status, changes, expected in [
        ("DONE", dict(body=dict(ack_ref="ack", decision_id="dec_demo_1")), "REPLAY"),
        ("EXPIRED", {}, "IDEMPOTENCY_REPLAY_EXPIRED"), ("IN_PROGRESS", {}, "OPERATION_IN_PROGRESS"),
        ("REVOKED", {}, "FORBIDDEN"), ("DONE", dict(expected_version=4), "IDEMPOTENCY_CONFLICT"),
        ("EXPIRED", dict(body=dict(decision_id="other")), "IDEMPOTENCY_CONFLICT"),
        ("IN_PROGRESS", dict(query=dict(mode="other")), "IDEMPOTENCY_CONFLICT"),
        ("DONE", dict(target="/api/v1/transfers/other/confirm"), "IDEMPOTENCY_CONFLICT"),
    ]:
        yield dict(request=request | changes, stored_hash=digest(request), status=status, expected=expected)
