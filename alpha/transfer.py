"""Reference outcomes for failure injection and control completion at the contract boundary."""

from dataclasses import dataclass, replace
from datetime import datetime


def evaluation(action, approved_fallback, authority_live, durable):
    if not durable:
        return 503, None, "GET_BEFORE_RETRY"
    if not authority_live:
        return 200, ("RETRY_REQUIRED", None), "RETRY_REQUIRED"
    states = {
        "DENY": "DENIED",
        "HOLD": "HELD",
        "ALLOW": "ALLOW_READY",
        "STEP_UP": "STEP_UP_PENDING",
        "WARN": "WARN_PENDING",
    }
    if action in states:
        return 200, ("OK", action), states[action]
    if approved_fallback in states:
        return 200, ("DEGRADED", approved_fallback), states[approved_fallback]
    return 200, ("UNAVAILABLE", None), "RETRY_REQUIRED"


@dataclass(frozen=True)
class Warning:
    tenant: str
    owner: str
    decision: str
    intent_hash: str
    intent_version: int
    nonce: str
    expires: datetime
    state: str = "WARN_PENDING"
    receipt: str | None = None
    operation: str | None = None

    def acknowledge(self, principal, current, request, now, operation, active=True):
        if not active or principal != (self.tenant, self.owner):
            return self, "RESOURCE_NOT_FOUND"
        if request != dict(
            decision_id=self.decision,
            intent_version=self.intent_version,
            nonce=self.nonce,
            acknowledged=True,
        ):
            return self, "CONTROL_INCOMPLETE"
        if self.receipt:
            return (
                self,
                self.receipt if operation == self.operation else "CONTROL_INCOMPLETE",
            )
        if now >= self.expires or current != (
            self.intent_hash,
            self.intent_version,
            self.decision,
            self.state,
        ):
            return self, "REEVALUATION_REQUIRED"
        if self.state != "WARN_PENDING":
            return self, "STATE_CONFLICT"
        receipt = "ack-" + self.decision
        return replace(self, receipt=receipt, operation=operation), receipt
