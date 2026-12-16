"""Closed v1 wire types. Rebuild by running tests/decision/run.py --write."""

import json
from pathlib import Path

ASSESSMENT_ID = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "contracts/model-schemas/assessment-id.schema.json"
    ).read_bytes()
)


def obj(**fields):
    return dict(
        type="object",
        properties=fields,
        required=list(fields),
        additionalProperties=False,
    )


def nullable(field):
    return {"anyOf": [field, {"type": "null"}]}


def choices(*values):
    return {"enum": values}


def array(item, minimum=0):
    return dict(type="array", items=item, uniqueItems=True, minItems=minimum)


def condition(test, **fields):
    return {"if": {"properties": test}, "then": {"properties": fields}}


ID = dict(type="string", pattern="^[A-Za-z0-9_.:-]{1,128}$")
UUID = dict(
    type="string",
    pattern="^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
)
TIME = dict(
    type="string", format="date-time", pattern=r":[0-5][0-9](?:\.[0-9]{1,3})?Z$"
)
HASH = dict(type="string", pattern="^[0-9a-f]{64}$")
POS = dict(type="integer", minimum=1, maximum=9007199254740991)
UNIT = dict(type="number", minimum=0, maximum=1)
STATUS = choices("OK", "DEGRADED", "RETRY_REQUIRED", "UNAVAILABLE")
ACTION = choices("ALLOW", "WARN", "STEP_UP", "HOLD", "DENY")
LIVE = {"operational_status": choices("OK", "DEGRADED")}
FAILED = {"operational_status": choices("RETRY_REQUIRED", "UNAVAILABLE")}
NULL = {"type": "null"}
RETRY = array(choices("RETRY", "CANCEL", "STATUS"), 1)
NEXT = array(
    choices(
        "CONFIRM",
        "CONFIRM_WARNING",
        "STEP_UP",
        "CANCEL",
        "STATUS",
        "REEVALUATE",
        "RETRY",
        "REQUEST_REVIEW",
        "SUBMIT_EVIDENCE",
    ),
    1,
)
MATRIX = [
    condition(LIVE, action=ACTION, expires_at=TIME),
    condition(FAILED, action=NULL),
]


def assessment():
    reason = obj(
        reason_instance_id=ID,
        reason_code=ID,
        kind=choices("FACT", "MODEL_ATTRIBUTION", "UNCERTAINTY"),
        source_ref=nullable(ID),
    )
    result = obj(
        task=nullable(ID),
        score=nullable(dict(type="number")),
        score_type=choices("PROBABILITY", "HEURISTIC", "NONE"),
        calibration_version=nullable(ID),
        coverage=nullable(UNIT),
        uncertainty=nullable(UNIT),
        quality_flags=array(ID),
        feature_snapshot_id=nullable(ID),
        reason_instances=array(reason),
    )
    result["allOf"] = [
        condition(dict(score_type=choices("NONE")), score=NULL),
        condition(dict(score_type=choices("HEURISTIC")), score=dict(type="number")),
        condition(
            dict(score_type=choices("PROBABILITY")),
            score=UNIT,
            task=ID,
            calibration_version=ID,
        ),
    ]
    return result


def envelope():
    confirm, warn, identity, context, grant = (
        "NORMAL_CONFIRM",
        "WARN_ACK",
        "IDENTITY_CHALLENGE",
        "CONTEXT_VERIFICATION",
        "REVIEW_GRANT",
    )
    control = obj(
        type=choices(confirm, warn, identity, context, grant),
        challenge_id=nullable(ID),
        reason_instance_ids=array(ID),
        waivable_reason_ids=array(ID),
        expires_at=TIME,
        completion_condition=choices(
            "CONFIRMED", "ACKNOWLEDGED", "AUTHENTICATED", "VERIFIED", "APPROVED"
        ),
    )
    control["allOf"] = [
        condition(
            dict(type=choices(k)),
            completion_condition=choices(v),
            challenge_id=ID if k in (identity, context) else NULL,
            waivable_reason_ids=array(ID, 1) if k == grant else dict(maxItems=0),
        )
        for k, v in zip(
            control["properties"]["type"]["enum"],
            control["properties"]["completion_condition"]["enum"],
        )
    ]
    scope = obj(
        intent_hash=HASH,
        intent_version=POS,
        reason_instance_ids=array(ID, 1),
        review_request_id=ID,
        review_grant_id=nullable(ID),
        expires_at=TIME,
    )
    epoch = obj(resource_type=ID, resource_id=ID, epoch=POS)
    result = obj(
        schema_version={"const": 1},
        tenant_id=UUID,
        decision_id=UUID,
        intent_id=UUID,
        intent_version=POS,
        intent_hash=HASH,
        action=nullable(ACTION),
        operational_status=STATUS,
        risk_assessment=nullable(assessment()),
        feature_snapshot_id=nullable(UUID),
        model_version=nullable(ID),
        policy_version=nullable(ID),
        fallback_rule_id=nullable(ID),
        reason_instance_ids=array(ID),
        required_controls=array(control),
        review_scope=nullable(scope),
        authority_epochs=array(epoch),
        evaluated_at=TIME,
        expires_at=nullable(TIME),
        allowed_next_actions=NEXT,
        supersedes=nullable(UUID),
        decision_envelope_hash=HASH,
    )

    def contains(*kinds):
        return {"contains": {"properties": {"type": choices(*kinds)}}}

    result["allOf"] = MATRIX + [
        condition(
            LIVE,
            policy_version=ID,
            authority_epochs=dict(minItems=1),
            reason_instance_ids=dict(minItems=1),
        ),
        condition(
            FAILED,
            allowed_next_actions=RETRY,
            required_controls=dict(maxItems=0),
            review_scope=NULL,
        ),
        condition(dict(operational_status=choices("DEGRADED")), fallback_rule_id=ID),
        condition(
            dict(operational_status=choices("OK", "RETRY_REQUIRED", "UNAVAILABLE")),
            fallback_rule_id=NULL,
        ),
        condition(
            dict(action=choices("ALLOW", "WARN", "STEP_UP")),
            required_controls=contains(confirm),
        ),
        condition(dict(action=choices("WARN")), required_controls=contains(warn)),
        condition(
            dict(action=choices("STEP_UP")),
            required_controls=contains(identity, context),
        ),
        condition(dict(action=choices("HOLD")), review_scope={"type": "object"}),
        condition(
            dict(action=choices("HOLD", "DENY")),
            allowed_next_actions=array(
                choices("CANCEL", "STATUS", "REQUEST_REVIEW", "SUBMIT_EVIDENCE"), 1
            ),
        ),
    ]
    return result


def schemas():
    notice = obj(
        title=dict(type="string", minLength=1, maxLength=120),
        message_key=ID,
        recommended_next_steps=array(
            choices(
                "CANCEL",
                "VERIFY_INDEPENDENTLY",
                "RETRY",
                "STATUS",
                "CONTACT_SUPPORT",
                "CONFIRM",
                "STEP_UP",
            )
        ),
    )
    consumer = obj(
        transfer_id=ID,
        decision_id=ID,
        state_version=POS,
        intent_version=POS,
        state=choices(
            "ALLOW_READY",
            "WARN_PENDING",
            "STEP_UP_PENDING",
            "HELD",
            "DENIED",
            "RETRY_REQUIRED",
            "POSTED",
            "EXPIRED",
            "CANCELLED",
        ),
        operational_status=STATUS,
        action=nullable(ACTION),
        expires_at=nullable(TIME),
        allowed_actions=NEXT,
        user_notice=notice,
    )
    consumer["allOf"] = MATRIX + [
        condition(FAILED, state=choices("RETRY_REQUIRED"), allowed_actions=RETRY)
    ]
    partner = obj(
        assessment_id=ASSESSMENT_ID,
        operational_status=STATUS,
        action=nullable(ACTION),
        expires_at=nullable(TIME),
        reason_categories=array(
            choices(
                "PAYEE", "BEHAVIOUR", "CONTENT", "VERIFICATION", "TECHNICAL", "POLICY"
            )
        ),
    )
    partner["allOf"] = MATRIX
    advisory = obj(
        schema_version={"const": 1},
        tenant_id=ID,
        intent_id=ID,
        intent_version=POS,
        intent_hash=HASH,
        risk_assessment=assessment(),
        policy_version=ID,
        model_version=nullable(ID),
        advisory_action=nullable(ACTION),
    )
    for name, schema in [
        ("decision-envelope", envelope()),
        ("risk-advisory", advisory),
        ("consumer-decision", consumer),
        ("partner-decision", partner),
    ]:
        data = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": f"https://sentinel.invalid/{name}.schema.json",
            **schema,
        }
        yield (
            f"contracts/model-schemas/{name}.schema.json",
            json.dumps(data, indent=2) + "\n",
        )
