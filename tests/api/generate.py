"""Rebuild the bundled OpenAPI 3.1.1 contract and standalone RFC 9457 artifacts."""

import json
import re
from pathlib import Path

from problems import CATALOG, problem_details
from routes import ROUTES
from shapes import ASSESSMENT_ID, ID, REQUESTS, RESPONSES, UTC, page, ref

ROOT = Path(__file__).resolve().parents[2]
API = ROOT / "contracts/openapi"
MODELS = ROOT / "contracts/model-schemas"
SCHEMAS = {
    "DecisionEnvelope": "decision-envelope",
    "PartnerDecision": "partner-decision",
    "ConsumerDecision": "consumer-decision",
    "RiskAdvisory": "risk-advisory",
}
ROLES = {
    "CONSUMER": "Own resource and live consent for content. Receipt visibility checked separately.",
    "ANALYST": "Assigned case or permitted queue only. Decision detail requires a current assignment.",
    "REVIEWER": "Assigned independent reviewer. No self-approval.",
    "RISK_ENGINEER": "Tenant registry draft and validation permissions.",
    "RISK_APPROVER": "Independent approval of the current compatible artifact with the exact checksum.",
    "ADMIN": "Tenant correction or reconciliation scope. No direct ledger writes.",
    "LAB_OPERATOR": "Isolated synthetic namespace only.",
    "SERVICE_IDENTITY": "Signed Core service identity with risk evaluation scope only.",
    "PARTNER": "Client credentials bound to host and tenant. No payment authority or internal reason details.",
}
SECURITY = {
    "User": {
        "type": "openIdConnect",
        "openIdConnectUrl": "/.well-known/openid-configuration",
    },
    "Internal": {
        "type": "mutualTLS",
        "description": "Validate signed service identity and audience.",
    },
    "Host": {
        "type": "oauth2",
        "flows": {
            "clientCredentials": {
                "tokenUrl": "/oauth/token",
                "scopes": {
                    "assess": "Read and create own assessments",
                    "feedback": "Submit unverified outcomes",
                },
            }
        },
    },
}
KEY = {"type": "string", "pattern": "^[!-~]{16,128}$"}
TAG = {"type": "string", "pattern": '^"[1-9][0-9]*"$'}
TRACE = {"type": "string", "pattern": "^00-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}$"}
RETENTION = {
    "fingerprintVersion": 1,
    "replaySeconds": 604800,
    "clientRetrySeconds": 86400,
    "leaseSeconds": 30,
    "financialTombstone": "ledger lifetime",
    "otherTombstone": "resource lifetime",
    "keyScope": ["tenant", "principal", "method", "route", "target", "key_hmac"],
    "fingerprint": [
        "schema_version",
        "method",
        "route",
        "target",
        "semantic_query",
        "body_rfc8785",
        "if_match",
    ],
    "recovery": "After timeout read status then retry the same key, reference, precondition and body. Reauthorize before replay. A completed replay returns its original revision and receipt even after later state changes. Never recreate an expired financial request.",
}


def parameter(name, location, schema, required=True):
    return {"name": name, "in": location, "schema": schema, "required": required}


def media(schema, kind="application/json"):
    return {kind: {"schema": schema}}


def header(schema, required=True):
    return {"required": required, "schema": schema}


def operation(row):
    method, path, role, request, status, response, command = row.split()
    ids = re.findall(r"\{(\w+)\}", path)
    path_schema = ASSESSMENT_ID if path == "/integrations/assessments/{id}" else ID
    params = [parameter(name, "path", path_schema) for name in ids]
    params += [
        parameter("X-Request-ID", "header", ID),
        parameter("traceparent", "header", TRACE, False),
    ]
    if response.endswith("*") or path.endswith(("/relationships", "/graph")):
        params += [
            parameter("cursor", "query", ID, False),
            parameter(
                "limit",
                "query",
                {"type": "integer", "minimum": 1, "maximum": 100},
                False,
            ),
        ]
    if path.endswith(("/relationships", "/graph")):
        params += [
            parameter("anchor", "query", ID),
            parameter("as_of", "query", UTC),
            parameter("relation", "query", ID, False),
        ]
    if path.startswith("/investigate/") and method == "GET":
        params += [
            parameter("as_of", "query", UTC, False),
            parameter("status", "query", ID, False),
        ]
    headers = {
        "ETag": header(TAG),
        "Cache-Control": header({"const": "no-store"}),
        "X-Request-ID": header(ID),
    }
    security = {"User": []}
    if role == "SERVICE_IDENTITY":
        security = {"Internal": []}
    if role == "PARTNER":
        security = {"Host": ["feedback" if path.endswith("/outcomes") else "assess"]}
    op = {
        "operationId": method.lower() + re.sub(r"\W+", "_", path).rstrip("_"),
        "x-role": role,
        "x-scope": ROLES[role],
        "security": [security],
        "parameters": params,
    }
    if command != "-":
        op["x-command"] = command
        params.append(parameter("Idempotency-Key", "header", KEY))
        headers["Idempotency-Replayed"] = header({"type": "boolean"})
        if ids:
            params.append(parameter("If-Match", "header", TAG))
    if command.startswith("review_request.") and command != "review_request.open":
        op["description"] = (
            "Use the review request ETag. Verify request, linked case and route agree. Both aliases delegate to the same versioned command."
        )
    if response in ("ConsumerDecision", "TransferStatus", "Completion"):
        headers["X-Control-Nonce"] = header(ID, False) | {
            "description": "Issue a scoped single-use nonce for each permitted next control or confirm. Bind server-side to intent hash, decision, revision and expiry."
        }
    if request != "-":
        op["requestBody"] = {"required": True, "content": media(ref(request))}
    success = {
        "description": response,
        "headers": headers,
        "content": media(
            page(response[:-1]) if response.endswith("*") else ref(response)
        ),
    }
    op["responses"] = {
        status: success,
        "default": {"$ref": "#/components/responses/Error"},
    }
    return path, method.lower(), op


def openapi():
    paths = {}
    for row in ROUTES:
        path, method, op = operation(row)
        assert method not in paths.setdefault(path, {}), row
        paths[path][method] = op
    decisions = {
        key: json.loads((MODELS / f"{name}.schema.json").read_text(encoding="utf-8"))
        for key, name in SCHEMAS.items()
    }
    error = {
        "description": "RFC 9457. HTTP status must match the body. Retry-After in seconds matches retry_after_seconds when supplied.",
        "headers": {
            "Retry-After": header({"type": "integer", "minimum": 1}, False),
            "Cache-Control": header({"const": "no-store"}),
            "X-Request-ID": header(ID),
        },
        "content": media(ref("ProblemDetails"), "application/problem+json"),
    }
    return {
        "openapi": "3.1.1",
        "jsonSchemaDialect": "https://json-schema.org/draft/2020-12/schema",
        "info": {
            "title": "Sentinel sandbox API",
            "version": "1.4.0",
            "description": "Authenticate every request and derive tenant from principal. Enforce current role, resource scope, consent and version before writes. Agents cannot invoke mutation endpoints. Read GET for authoritative state. DENY, HOLD, WARN and committed null-action responses are successful outcomes.",
        },
        "servers": [{"url": "/api/v1"}],
        "x-idempotency": RETENTION,
        "paths": paths,
        "components": {
            "securitySchemes": SECURITY,
            "responses": {"Error": error},
            "schemas": REQUESTS
            | RESPONSES
            | decisions
            | {"ProblemDetails": problem_details()},
        },
    }


def yaml_bundle(doc):
    """One operation per line for stable diffs. JSON flow mappings are valid YAML."""

    def flow(value):
        return json.dumps(value, ensure_ascii=False)

    lines = []
    for key, value in doc.items():
        if key not in ("paths", "components"):
            lines.append(f"{key}: {flow(value)}")
            continue
        lines.append(f"{key}:")
        for name, children in value.items():
            lines.append(f"  {name}:")
            lines.extend(
                f"    {child}: {flow(item)}" for child, item in children.items()
            )
    return "\n".join(lines) + "\n"


def artifacts():
    return {
        "openapi.yaml": yaml_bundle(openapi()),
        "error-codes.json": json.dumps(CATALOG, indent=2) + "\n",
        "problem-details.schema.json": json.dumps(problem_details(), indent=2) + "\n",
    }


if __name__ == "__main__":
    for filename, content in artifacts().items():
        (API / filename).write_text(content, encoding="utf-8", newline="\n")
