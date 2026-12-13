"""Paired shadow replay. Both runs read the same synthetic host decisions."""

from hashlib import sha256
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
import yaml

from . import encoded, read

SCENARIOS = (
    ("accepted", "POSTED", "ALLOW"),
    ("warn", "CANCELLED", "WARN"),
    ("extra-check", "DECLINED", "STEP_UP"),
    ("review", "UNKNOWN", "HOLD"),
    ("refusal", "POSTED", "DENY"),
    ("timeout", "CANCELLED", None),
)


def traffic():
    sample = read("contracts/fixtures/host.json")["Assessment"]
    return [
        {
            "request": sample
            | {"host_intent_ref": name, "amount_minor": (i + 1) * 250000},
            "host_outcome": outcome,
        }
        for i, (name, outcome, _) in enumerate(SCENARIOS)
    ]


def replay(batch, shadow):
    schemas = yaml.safe_load(Path("contracts/openapi/openapi.yaml").read_bytes())[
        "components"
    ]["schemas"]
    sample = read("contracts/fixtures/host.json")
    actions = {name: action for name, _, action in SCENARIOS}
    rows = []
    for record in batch:
        request = record["request"]
        name = request["host_intent_ref"]
        Draft202012Validator(
            schemas["Assessment"], format_checker=FormatChecker()
        ).validate(request)
        row = dict(host_intent_ref=name, result=record["host_outcome"])
        if shadow:
            action = actions[name]
            decision = sample["PartnerDecision"] | {
                "assessment_id": "shadow_" + name,
                "action": action,
            }
            if action is None:
                decision.update(
                    operational_status="UNAVAILABLE",
                    expires_at=None,
                    reason_categories=["TECHNICAL"],
                )
            feedback = sample["Outcome"] | {
                "client_reference": "outcome_" + name,
                "assessment_id": decision["assessment_id"],
                "result": record["host_outcome"],
            }
            for kind, payload in (("PartnerDecision", decision), ("Outcome", feedback)):
                Draft202012Validator(
                    schemas[kind], format_checker=FormatChecker()
                ).validate(payload)
            row.update(advisory=decision, unverified_feedback=feedback)
        rows.append(row)
    return {"traffic_sha256": sha256(encoded(batch).encode()).hexdigest(), "rows": rows}


def outputs():
    baseline = replay(traffic(), False)
    shadow = replay(traffic(), True)
    return {
        "contracts/fixtures/host-comparison.json": encoded(
            dict(baseline=baseline, shadow=shadow)
        )
    }
