import json
import hashlib
from pathlib import Path

import rfc8785
import yaml
from openapi_spec_validator import validate
from jsonschema import Draft202012Validator, FormatChecker

from generate import artifacts, openapi

ROOT = Path(__file__).resolve().parents[2]
API = ROOT / "contracts/openapi"
FIXTURES = ROOT / "contracts/fixtures"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_problems():
    fixture = read(FIXTURES / "http.json")
    schema = read(API / "problem-details.schema.json")
    Draft202012Validator.check_schema(schema)
    validate = Draft202012Validator(schema, format_checker=FormatChecker())
    validate.validate(fixture["problem"])
    for change in fixture["invalid_problem_changes"]:
        assert not validate.is_valid(fixture["problem"] | change), change


def fingerprint(request, tag=None):
    canonical = dict(
        schema_version=1,
        method="POST",
        route="/transfers",
        target=None,
        semantic_query={},
        body_rfc8785=request,
        if_match=tag,
    )
    return hashlib.sha256(rfc8785.dumps(canonical)).digest()


def check_replay(doc):
    rules = doc["x-idempotency"]
    vectors = read(FIXTURES / "idempotency.json")
    assert [
        rules[k] for k in ("leaseSeconds", "replaySeconds", "clientRetrySeconds")
    ] == [vectors[k] for k in ("lease_seconds", "replay_seconds", "retry_seconds")]
    request = read(FIXTURES / "http.json")["request"]
    stored = fingerprint(request)
    assert stored == fingerprint(dict(reversed(list(request.items()))))
    assert stored != fingerprint(request, '"2"')
    for v in vectors["scenarios"]:
        body = request | v.get("body", {})
        key = vectors["other_key"] if v.get("new_key") else vectors["key"]
        if not v.get("authorized", True):
            outcome = "RESOURCE_NOT_FOUND"
        elif fingerprint(body) != stored:
            outcome = (
                "IDEMPOTENCY_CONFLICT"
                if key == vectors["key"]
                else "CLIENT_REFERENCE_CONFLICT"
            )
        elif v.get("elapsed", 0) >= rules["replaySeconds"]:
            outcome = "IDEMPOTENCY_REPLAY_EXPIRED"
        else:
            outcome = "REPLAY"
        assert outcome == v["expected"], v


def check_assessment_ids(paths, schemas, shadow):
    params = paths["/integrations/assessments/{id}"]["get"]["parameters"]
    (path_id,) = [p["schema"] for p in params if p["in"] == "path"]
    partner = read(ROOT / "contracts/model-schemas/partner-decision.schema.json")
    cases = [
        (True, ["x", "A-9_z", "a.b", "a:b", "...", "X" * 128]),
        (
            False,
            [
                "",
                ".",
                "..",
                "x/y",
                "%2E",
                "x?y",
                "#",
                "x ",
                "é",
                "X" * 129,
                "a\n",
                "a\r",
                "a\u2028",
                None,
                12,
            ],
        ),
    ]
    for name in ("PartnerDecision", "Outcome"):
        assert schemas[name]["properties"]["assessment_id"] == path_id, name
    assert partner["properties"]["assessment_id"] == path_id
    for expected, values in cases:
        for value in values:
            assert Draft202012Validator(path_id).is_valid(value) == expected, value
            for name in ("PartnerDecision", "Outcome"):
                body = shadow[name] | {"assessment_id": value}
                assert Draft202012Validator(schemas[name]).is_valid(body) == expected, (
                    body
                )


def check_api():
    for filename, body in artifacts().items():
        assert (API / filename).read_bytes() == body.encode(), filename
    doc = yaml.safe_load((API / "openapi.yaml").read_bytes())
    assert doc == openapi()
    validate(doc)
    paths = doc["paths"]
    schemas = doc["components"]["schemas"]
    shadow = read(FIXTURES / "host.json")
    check_assessment_ids(paths, schemas, shadow)
    for name, data in shadow.items():
        validator = Draft202012Validator(schemas[name], format_checker=FormatChecker())
        validator.validate(data)
        for field in ("tenant_id", "authorization", "score", "raw_evidence"):
            assert not validator.is_valid(data | {field: "restricted"})
    assert (
        shadow["Outcome"]["assessment_id"] == shadow["PartnerDecision"]["assessment_id"]
    )
    operations = set()
    for path, methods in paths.items():
        for method, op in methods.items():
            assert op["operationId"] not in operations
            operations.add(op["operationId"])
            auth = (
                "Host"
                if path.startswith("/integrations/")
                else "Internal"
                if path == "/risk/evaluate"
                else "User"
            )
            assert list(op["security"][0]) == [auth]
            assert (op["x-role"] == "PARTNER") == (auth == "Host")
            headers = {
                p["name"]
                for p in op["parameters"]
                if p["in"] == "header" and p["required"]
            }
            assert ("Idempotency-Key" in headers) == (method != "get")
            assert ("If-Match" in headers) == ("{" in path and method != "get")
            for code, response in op["responses"].items():
                if code == "default":
                    assert response == {"$ref": "#/components/responses/Error"}
                else:
                    assert {"ETag", "Cache-Control", "X-Request-ID"} <= response[
                        "headers"
                    ].keys()
                    if "assessments" in path:
                        assert response["description"] == "PartnerDecision"
    assert paths["/risk/decisions/{id}"]["get"]["x-role"] == "ANALYST"
    source = (ROOT / "SPEC.md").read_text(encoding="utf8")
    assert (
        "| GET | /risk/decisions/{id} | assigned analyst only, never partner or service |"
        in source
    )
    assert paths["/deletion-requests/{id}"]["get"]["x-role"] == "CONSUMER"
    assert set(schemas["Deletion"]["properties"]) == {
        "id",
        "version",
        "status",
        "updated_at",
        "eligible_completion_at",
        "exception_code",
    }
    deletion = Draft202012Validator(schemas["Deletion"], format_checker=FormatChecker())
    receipt = dict(
        id="req",
        version=2,
        status="PARTIAL",
        updated_at="2026-12-01T00:00:00Z",
        eligible_completion_at=None,
        exception_code="PURGE_PENDING",
    )
    deletion.validate(receipt)
    deletion.validate(
        receipt
        | dict(
            status="COMPLETED_ONLINE",
            exception_code="BACKUP_PENDING",
            eligible_completion_at="2026-12-08T00:00:00Z",
        )
    )
    deletion.validate(receipt | dict(status="COMPLETED", exception_code=None))
    for change in (
        dict(source_ref="private"),
        dict(exception_code="internal stack"),
        dict(exception_code=None),
        dict(status="COMPLETED"),
        dict(status="COMPLETED_ONLINE"),
    ):
        assert not deletion.is_valid(receipt | change)
    transfer = Draft202012Validator(schemas["Transfer"])
    for replay in read(FIXTURES / "decision-vectors.json")["replays"]:
        Draft202012Validator(schemas["Confirm"]).validate(
            replay["request"]["body_rfc8785"]
        )
    sample = read(FIXTURES / "http.json")["request"]
    transfer.validate(sample)
    for bad in (
        {"amount_minor": 0},
        {"amount_minor": 1.5},
        {"tenant_id": "other"},
        {"currency": "vnd"},
    ):
        assert not transfer.is_valid(sample | bad)
    ack = {
        "decision_id": "decision_demo",
        "intent_version": 1,
        "nonce": "nonce_once",
        "acknowledged": True,
    }
    Draft202012Validator(schemas["WarningAck"]).validate(ack)
    for other in ("Confirm", "StepUp"):
        assert not Draft202012Validator(schemas[other]).is_valid(ack)
    check_replay(doc)
    print("PASS OpenAPI 3.1.1", len(operations), "operations, error catalog and replay")


if __name__ == "__main__":
    check_problems()
    check_api()
