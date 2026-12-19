import json
from pathlib import Path

from problems import ID, VERSION

ASSESSMENT_ID = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "contracts/model-schemas/assessment-id.schema.json"
    ).read_bytes()
)

HASH = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
UTC = {"type": "string", "format": "date-time", "pattern": "Z$"}
COUNT = {"type": "integer", "minimum": 0, "maximum": 9007199254740991}
BOOL = {"type": "boolean"}
CURRENCY = {"type": "string", "pattern": "^[A-Z]{3}$"}
REFERENCE = ID | {
    "description": "Generate once before sending and retain across timeouts and client restarts until authoritative resolution."
}


def ref(name):
    return {"$ref": f"#/components/schemas/{name}"}


def enum(values):
    return {"type": "string", "enum": values.split()}


def array(items, minimum=0):
    return {
        "type": "array",
        "items": items,
        "uniqueItems": True,
        "maxItems": 100,
        "minItems": minimum,
    }


def record(*, optional=None, **fields):
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(fields),
        "properties": fields | (optional or {}),
    }


def resource(states, **fields):
    return record(id=ID, version=VERSION, status=enum(states), **fields)


def page(name):
    return record(
        items=array(ref(name)),
        as_of=UTC,
        has_more=BOOL,
        next_cursor={"anyOf": [ID, {"type": "null"}]},
    )


MONEY = dict(amount_minor=VERSION, currency=CURRENCY)
CONTROL = dict(decision_id=ID, intent_version=VERSION, nonce=ID)
DEADLINE = dict(intent_hash=HASH, intent_version=VERSION, expires_at=UTC)
PROPOSAL = dict(review_request_id=ID, reason_code=ID)
ACK = record(**CONTROL, acknowledged={"const": True})
ACK["description"] = (
    "WARN_ACK for the current warning only. Check the nonce against the exact intent hash, version, decision and expiry. Never posts or completes a challenge."
)
CONSENT_PURPOSE = enum("PAYEE_CHECK EVIDENCE_CHECK")
REQUESTS = {
    "ConsentGrant": record(purpose=CONSENT_PURPOSE, policy_version=ID),
    "Transfer": record(
        payer_account_id=ID,
        recipient_id=ID,
        **MONEY,
        client_reference=REFERENCE,
        optional={"evidence_ids": array(ID)},
    ),
    "Confirm": record(**CONTROL, optional={"completion_ids": array(ID, 1)}),
    "WarningAck": ACK,
    "StepUp": record(**CONTROL, challenge_id=ID, response_ref=ID),
    "VerifyRecipient": record(consent_id=ID, method=ID),
    "Bind": record(
        consent_id=ID, evidence_id=ID, evidence_revision=VERSION, intent_version=VERSION
    ),
    "Upload": record(
        consent_id=ID,
        media_type=enum("image/png image/jpeg"),
        size_bytes=VERSION,
        sha256=HASH,
    ),
    "Digest": record(sha256=HASH),
    "Check": record(
        consent_id=ID,
        optional={
            "text": {"type": "string", "minLength": 1, "maxLength": 4096},
            "evidence_ids": array(ID, 1),
        },
    )
    | {"minProperties": 2},
    "SubmitReport": record(
        subject_ref=ID, reason_code=ID, optional={"evidence_ids": array(ID)}
    ),
    "IncidentRequest": record(transfer_ids=array(ID, 1), reason_code=ID),
    "AppealRequest": record(resource_ref=ID, reason_code=ID),
    "Reason": record(reason_code=ID),
    "SupplyEvidence": record(evidence_ids=array(ID, 1), consent_id=ID),
    "RiskInput": record(
        schema_version={"const": 1},
        intent_id=ID,
        intent_version=VERSION,
        intent_hash=HASH,
        snapshot_id=ID,
        policy_version=ID,
        as_of=UTC,
    ),
    "Assessment": record(
        host_intent_ref=ID, payer_ref=ID, recipient_ref=ID, **MONEY, as_of=UTC
    ),
    "Outcome": record(
        client_reference=REFERENCE,
        assessment_id=ASSESSMENT_ID,
        observed_at=UTC,
        source_version=VERSION,
        result=enum("POSTED DECLINED CANCELLED UNKNOWN"),
    ),
    "Revision": record(
        change=enum("SPLIT MERGE CORRECT_MEMBERS"),
        member_ids=array(ID, 1),
        reason_code=ID,
    ),
    "Assign": record(assignee_id=ID),
    "Investigate": record(mode=enum("AUTO DETERMINISTIC SINGLE MULTI"), as_of=UTC),
    "FindingReview": record(
        verdict=enum("ACCEPT CORRECT REJECT"), reason_code=ID, source_refs=array(ID, 1)
    ),
    "ExportRequest": record(format=enum("JSON PDF"), purpose=ID),
    "RequestEvidence": record(owner_ref=ID, purpose=ID, deadline=UTC),
    "ReviewScope": record(intent_id=ID, **DEADLINE, reason_instance_ids=array(ID, 1)),
    "Proposal": record(**PROPOSAL, disposition=enum("RELEASE DENY REQUEST_MORE")),
    "Approval": record(**PROPOSAL, proposal_hash=HASH),
    "CorrectionRequest": record(source_ref=ID, source_revision=VERSION, reason_code=ID),
    "ApprovalRecord": record(sha256=HASH, reason_code=ID),
    "Cutoff": record(as_of=UTC, source_ref=ID),
    "Resolution": record(resolution_code=ID, evidence_refs=array(ID, 1)),
    "ArtifactInput": record(artifact_ref=ID, sha256=HASH, schema_version=VERSION),
    "Preview": record(validation_dataset_ref=ID, sha256=HASH),
    "Rollback": record(prior_version=ID, sha256=HASH, reason_code=ID),
    "LabConfig": record(dataset_id=ID, config_hash=HASH, seed=COUNT),
    "Scenario": record(scenario_id=ID, seed=COUNT),
}

TIMELINE = record(status=ID, at=UTC)
RELATION = record(source=ID, target=ID, relation=ID, source_refs=array(ID, 1))
INTENT = dict(transfer_id=ID, intent_version=VERSION, state_version=VERSION)
JOB = "QUEUED RUNNING COMPLETED FAILED CANCELLED"
RESPONSES = {
    "Consent": resource(
        "ACTIVE WITHDRAWN",
        purpose=CONSENT_PURPOSE,
        policy_version=ID,
        granted_at=UTC,
        optional={"withdrawn_at": UTC},
    ),
    "Profile": record(subject_ref=ID, scopes=array(ID)),
    "Account": record(
        account_id=ID, balance_minor=COUNT, currency=CURRENCY, version=VERSION
    ),
    "Transaction": record(
        receipt_id=ID, direction=enum("DEBIT CREDIT"), **MONEY, posted_at=UTC
    ),
    "Receipt": record(
        **INTENT, state={"const": "POSTED"}, receipt_id=ID, posted_at=UTC, **MONEY
    ),
    "Cancelled": record(**INTENT, state={"const": "CANCELLED"}),
    "Evaluating": record(**INTENT, state={"const": "EVALUATING"}),
    "TransferStatus": {
        "oneOf": [
            ref(name)
            for name in ("ConsumerDecision", "Receipt", "Cancelled", "Evaluating")
        ]
        + [record(**INTENT, state=enum("CREATED EXPIRED"))]
    },
    "Completion": record(
        **INTENT,
        completion_id=ID,
        expires_at=UTC,
        decision_id=ID,
        control=enum("WARN_ACK IDENTITY_CHALLENGE CONTEXT_VERIFICATION"),
    ),
    "Verification": resource(
        "PENDING MATCH CLOSE_MATCH NO_MATCH UNAVAILABLE",
        method=ID,
        optional={"expires_at": UTC},
    ),
    "Binding": record(**INTENT, binding_id=ID, status=enum("UNLINKED CANDIDATE")),
    "Revocation": record(**INTENT, binding_id=ID, status={"const": "REVOKED"}),
    "Capability": resource(
        "INITIATED",
        upload_url={"type": "string", "format": "uri", "pattern": "^https://"},
        expires_at=UTC,
    ),
    "Evidence": resource(
        "UPLOADED QUARANTINED PROCESSING READY REJECTED FAILED INITIATED",
        optional={"message_key": ID},
    ),
    "Deletion": resource(
        "RECEIVED ACCESS_REVOKED ENUMERATING PURGING VERIFYING COMPLETED_ONLINE COMPLETED PARTIAL BLOCKED",
        updated_at=UTC,
        eligible_completion_at={"anyOf": [UTC, {"type": "null"}]},
        exception_code={
            "enum": ["PURGE_PENDING", "REVIEW_REQUIRED", "BACKUP_PENDING", None]
        },
    ),
    "ScamCheck": resource(
        "QUEUED PROCESSING READY FAILED CANCELLED EXPIRED",
        optional={"label": ID, "advice_key": ID},
    ),
    "Report": resource("RECEIVED TRIAGED VERIFIED REJECTED INCONCLUSIVE REVOKED"),
    "Incident": resource(
        "RECEIVED TRIAGED INVESTIGATING ACTION_REQUIRED OUTCOME_READY CLOSED"
    ),
    "TimelineEvent": TIMELINE,
    "Appeal": resource(
        "SUBMITTED ASSIGNED UNDER_REVIEW UPHELD OVERTURNED INCONCLUSIVE NOTIFIED"
    ),
    "EvidenceRequest": resource("OPEN FULFILLED DECLINED EXPIRED CANCELLED"),
    "Notification": resource(
        "PENDING DELIVERED FAILED", template_key=ID, optional={"acknowledged_at": UTC}
    ),
    "Feedback": resource("UNVERIFIED", client_reference=ID),
    "Summary": record(
        as_of=UTC,
        distinct_cases=COUNT,
        distinct_alerts=COUNT,
        distinct_intents=COUNT,
        amount_basis=enum("UNIQUE_INTENTS POSTED_ONLY"),
        source_cursor=ID,
        version=VERSION,
        freshness=ID,
    ),
    "Alert": resource(
        "OPEN CLOSED", source_ref=ID, reason_code=ID, event_at=UTC, available_at=UTC
    ),
    "Group": resource(
        "ACTIVE CLOSED", reason_code=ID, source_ref=ID, as_of=UTC, member_refs=array(ID)
    ),
    "Capacity": record(as_of=UTC, available_slots=COUNT, pending=COUNT),
    "Case": resource(
        "OPEN REOPENED ASSIGNED INVESTIGATING REVIEW_PENDING RESOLVED DISMISSED INCONCLUSIVE",
        timeline=array(TIMELINE),
        optional={"assignee_id": ID},
    ),
    "Run": resource(
        "QUEUED SNAPSHOT_READY PLANNED RUNNING VERIFYING COMPLETED PARTIAL ABSTAINED FAILED CANCELLED TIMED_OUT STALE"
    ),
    "Brief": resource(
        "COMPLETED PARTIAL ABSTAINED", findings=array(ref("Finding")), as_of=UTC
    ),
    "Finding": resource(
        "VERIFIED CORRECTED REJECTED", finding_code=ID, citations=array(ID, 1)
    ),
    "Relationships": record(
        anchor=ID,
        as_of=UTC,
        total=COUNT,
        items=array(RELATION),
        truncated=BOOL,
        data_quality=enum("CURRENT PARTIAL UNAVAILABLE"),
        has_more=BOOL,
        next_cursor={"anyOf": [ID, {"type": "null"}]},
    ),
    "IntentLink": record(
        intent_id=ID, role=ID, linked_at=UTC, active=BOOL, resolution=ID
    ),
    "PendingProposal": resource(
        "PROPOSED",
        intent_id=ID,
        disposition=enum("RELEASE DENY REQUEST_MORE"),
        reason_code=ID,
        proposal_hash=HASH,
        **DEADLINE,
    ),
    "Review": resource(
        "OPEN PROPOSED APPROVED REJECTED CONSUMED REVOKED EXPIRED CANCELLED",
        intent_id=ID,
        **DEADLINE,
    ),
    "Correction": resource(
        "DETECTED QUARANTINED IMPACT_ANALYSIS CORRECTED PROPAGATING VALIDATED CLOSED UNRESOLVED",
        source_ref=ID,
    ),
    "Impact": record(resource_ref=ID, version=VERSION, outcome=ID),
    "Reconciliation": resource(JOB, cutoff=UTC, exception_count=COUNT),
    "ExceptionRecord": resource(
        "OPEN INVESTIGATING RESOLUTION_PROPOSED APPROVED RECONCILED UNRESOLVED",
        difference_type=ID,
    ),
    "Artifact": resource(
        "TRAINED REGISTERED DRAFT EVALUATED SHADOW APPROVED CANARY ACTIVE RETIRED ROLLED_BACK",
        sha256=HASH,
        optional={"metrics_ref": ID},
    ),
    "Dataset": record(dataset_id=ID, manifest_hash=HASH, namespace=ID),
    "Job": resource("QUEUED"),
    "LabRun": resource(
        JOB,
        progress={"type": "integer", "minimum": 0, "maximum": 100},
        optional={"metrics_ref": ID, "artifact_hashes": array(HASH)},
    ),
    "LabArtifact": record(artifact_id=ID, sha256=HASH, kind=ID),
}

RESPONSES["Deletion"]["oneOf"] = [
    {
        "properties": {
            "status": enum(states),
            "exception_code": {"const": code},
            "eligible_completion_at": UTC
            if code == "BACKUP_PENDING"
            else {"type": "null"},
        }
    }
    for states, code in (
        ("RECEIVED ACCESS_REVOKED ENUMERATING PURGING VERIFYING COMPLETED", None),
        ("PARTIAL", "PURGE_PENDING"),
        ("BLOCKED", "REVIEW_REQUIRED"),
        ("COMPLETED_ONLINE", "BACKUP_PENDING"),
    )
]
