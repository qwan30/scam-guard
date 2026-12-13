"""A3.2 error catalog. The OpenAPI document embeds this schema verbatim."""

AUTH = "AUTHORIZATION_FAILURE"
CONFLICT = "CONCURRENCY_CONFLICT"
VALIDATION = "BUSINESS_VALIDATION"
FAILURE = "OPERATIONAL_FAILURE"

ERRORS = [
    (
        400,
        VALIDATION,
        False,
        "MALFORMED_REQUEST IDEMPOTENCY_KEY_REQUIRED",
        "CORRECT_REQUEST",
    ),
    (401, AUTH, False, "AUTHENTICATION_REQUIRED", "AUTHENTICATE"),
    (403, AUTH, False, "FORBIDDEN", "STOP"),
    (404, AUTH, False, "RESOURCE_NOT_FOUND", "STOP"),
    (
        409,
        CONFLICT,
        False,
        "IDEMPOTENCY_CONFLICT STATE_CONFLICT REEVALUATION_REQUIRED CLIENT_REFERENCE_CONFLICT",
        "REFRESH",
    ),
    (409, CONFLICT, True, "OPERATION_IN_PROGRESS", "POLL_SAME_OPERATION"),
    (
        410,
        CONFLICT,
        False,
        "IDEMPOTENCY_REPLAY_EXPIRED RESOURCE_EXPIRED",
        "LOOK_UP_ORIGINAL",
    ),
    (412, CONFLICT, False, "VERSION_CONFLICT", "REFRESH"),
    (428, CONFLICT, False, "PRECONDITION_REQUIRED", "REFRESH"),
    (
        422,
        VALIDATION,
        False,
        "INVALID_AMOUNT INVALID_RECIPIENT INSUFFICIENT_FUNDS INSUFFICIENT_FUNDS_AFTER_REVIEW CONTROL_INCOMPLETE",
        "CORRECT_REQUEST",
    ),
    (429, "QUOTA", True, "QUOTA_EXCEEDED", "BACKOFF_SAME_KEY"),
    (503, FAILURE, True, "DEPENDENCY_UNAVAILABLE OUTCOME_UNKNOWN", "GET_BEFORE_RETRY"),
    (503, FAILURE, False, "LEDGER_RECONCILIATION_REQUIRED", "RECONCILE"),
    (500, FAILURE, False, "INTERNAL_ERROR", "CHECK_STATUS"),
]

CATALOG = {
    code: dict(status=status, category=category, retryable=retryable, recovery=recovery)
    for status, category, retryable, codes, recovery in ERRORS
    for code in codes.split()
}

ID = {"type": "string", "pattern": "^[a-zA-Z0-9_-]{1,128}$"}
VERSION = {"type": "integer", "minimum": 1, "maximum": 9007199254740991}
SAFE_TEXT = {
    "type": "string",
    "minLength": 1,
    "maxLength": 256,
    "pattern": r"^[^@<>{}\r\n\\]*$",
    "not": {"pattern": r"\d{6}|Bearer |https?://|Traceback"},
}


def problem_details():
    variants = []
    for status, category, retryable, codes, _ in ERRORS:
        variant = {
            "properties": {
                "status": {"const": status},
                "category": {"const": category},
                "retryable": {"const": retryable},
                "error_code": {"enum": codes.split()},
            }
        }
        if codes == "OPERATION_IN_PROGRESS":
            variant["required"] = ["operation_ref", "retry_after_seconds"]
        elif status not in (429, 503):
            variant["properties"]["retry_after_seconds"] = False
        if category == AUTH:
            variant["properties"].update(
                authoritative_state=False, expected_version=False, operation_ref=False
            )
        variants.append(variant)
    required = {
        "type": {
            "type": "string",
            "pattern": "^(about:blank|urn:sentinel:problem:[a-z-]+)$",
        },
        "title": SAFE_TEXT,
        "detail": SAFE_TEXT,
        "instance": {
            "type": "string",
            "pattern": "^urn:sentinel:request:[a-zA-Z0-9_-]{1,128}$",
        },
        "status": {"type": "integer"},
        "category": {"type": "string"},
        "error_code": {"type": "string", "enum": sorted(CATALOG)},
        "retryable": {"type": "boolean"},
        "request_id": ID,
        "trace_id": ID,
    }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://sentinel.invalid/problem-details.schema.json",
        "type": "object",
        "additionalProperties": False,
        "description": "Use approved localized templates only. Never interpolate requests, evidence or exception text. Include state and references only after an access check.",
        "required": list(required),
        "properties": required
        | {
            "authoritative_state": {"type": "string", "pattern": "^[A-Z_]{1,64}$"},
            "expected_version": VERSION,
            "operation_ref": ID,
            "retry_after_seconds": {"type": "integer", "minimum": 1},
        },
        "oneOf": variants,
    }
