from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Literal, Protocol
from uuid import UUID, uuid4

from .runtime import AgentRun, CaseSnapshot, Finding, InvestigationRuntime


class TransactionConnection(Protocol):
    def transaction(self) -> Any: ...

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> Any: ...


class InvestigationStoreError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class DurableRun:
    claim: dict[str, Any]
    result: AgentRun | None
    checkpoint: dict[str, Any] | None
    finish: dict[str, Any] | None


class PostgresInvestigationStore:
    def __init__(self, conn: TransactionConnection, tenant_id: UUID | str) -> None:
        self._conn = conn
        self._tenant_id = str(UUID(str(tenant_id)))

    def claim(self, run_id: UUID | str, worker_token: UUID | str, lease_seconds: int) -> dict[str, Any]:
        if not _is_int(lease_seconds) or not 1 <= lease_seconds <= 300:
            raise InvestigationStoreError("lease_seconds must be between 1 and 300")
        return self._call(
            "SELECT investigation_claim(%s,%s,%s)",
            (str(UUID(str(run_id))), str(UUID(str(worker_token))), lease_seconds),
        )

    def heartbeat(
        self, run_id: UUID | str, worker_token: UUID | str, fence_token: int, lease_seconds: int
    ) -> dict[str, Any]:
        if (
            not _is_int(fence_token)
            or not _is_int(lease_seconds)
            or not 1 <= lease_seconds <= 300
            or fence_token < 1
        ):
            raise InvestigationStoreError("invalid heartbeat fence or lease")
        return self._call(
            "SELECT investigation_heartbeat(%s,%s,%s,%s)",
            (str(UUID(str(run_id))), str(UUID(str(worker_token))), fence_token, lease_seconds),
        )

    def checkpoint(
        self,
        run_id: UUID | str,
        worker_token: UUID | str,
        fence_token: int,
        task: str,
        input_hash: str,
        task_version: str,
        stage: Literal["SNAPSHOT_READY", "PLANNED", "RUNNING", "VERIFYING"],
        snapshot_hash: str,
        source_refs: list[dict[str, Any]],
        typed_output: dict[str, Any],
    ) -> dict[str, Any]:
        if (
            not isinstance(task, str)
            or not 1 <= len(task) <= 128
            or not isinstance(task_version, str)
            or not 1 <= len(task_version) <= 128
            or not isinstance(stage, str)
            or stage not in {"SNAPSHOT_READY", "PLANNED", "RUNNING", "VERIFYING"}
            or not _is_int(fence_token)
            or fence_token < 1
            or not _is_hash(input_hash)
            or not _is_hash(snapshot_hash)
        ):
            raise InvestigationStoreError("invalid checkpoint identity")
        refs = _validate_source_refs(source_refs)
        output = _validate_typed_output(typed_output)
        return self._call(
            "SELECT investigation_checkpoint(%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb)",
            (
                str(UUID(str(run_id))),
                str(UUID(str(worker_token))),
                fence_token,
                task,
                input_hash,
                task_version,
                stage,
                snapshot_hash,
                json.dumps(refs, separators=(",", ":")),
                json.dumps(output, separators=(",", ":")),
            ),
        )

    def finish(
        self,
        run_id: UUID | str,
        worker_token: UUID | str,
        fence_token: int,
        status: Literal["COMPLETED", "PARTIAL", "ABSTAINED", "FAILED", "CANCELLED", "TIMED_OUT", "STALE"],
    ) -> dict[str, Any]:
        if (
            not _is_int(fence_token)
            or fence_token < 1
            or not isinstance(status, str)
            or status
            not in {"COMPLETED", "PARTIAL", "ABSTAINED", "FAILED", "CANCELLED", "TIMED_OUT", "STALE"}
        ):
            raise InvestigationStoreError("invalid finish fence")
        return self._call(
            "SELECT investigation_finish(%s,%s,%s,%s)",
            (str(UUID(str(run_id))), str(UUID(str(worker_token))), fence_token, status),
        )

    def run_deterministic(
        self,
        run_id: UUID | str,
        snapshot: CaseSnapshot,
        current_case_revision: int,
        worker_token: UUID | str | None = None,
        lease_seconds: int = 5,
        runtime: InvestigationRuntime | None = None,
    ) -> DurableRun:
        if str(snapshot.tenant_id) != self._tenant_id:
            raise InvestigationStoreError("snapshot tenant does not match store tenant")
        token = UUID(str(worker_token)) if worker_token else uuid4()
        claim = self.claim(run_id, token, lease_seconds)
        if claim.get("status") != "RUNNING":
            return DurableRun(claim, None, None, None)
        fence = int(claim["fence_token"])
        investigator = runtime or InvestigationRuntime()
        result = investigator.run(snapshot, "DETERMINISTIC", current_case_revision)
        finding = result.findings[0] if result.findings else None
        refs = _finding_refs(finding)
        output = _finding_output(finding)
        input_hash = hashlib.sha256(
            f"{snapshot.manifest_hash}|DETERMINISTIC|{result.verifier_version}".encode()
        ).hexdigest()
        checkpoint = self.checkpoint(
            run_id,
            token,
            fence,
            "deterministic-investigation",
            input_hash,
            result.verifier_version,
            "VERIFYING",
            snapshot.manifest_hash,
            refs,
            output,
        )
        if checkpoint.get("status") not in {"CHECKPOINTED", "IDEMPOTENT"}:
            finish = self.finish(run_id, token, fence, "FAILED")
            return DurableRun(claim, result, checkpoint, finish)
        finish = self.finish(run_id, token, fence, _finish_status(result))
        return DurableRun(claim, result, checkpoint, finish)

    def _call(self, query: str, params: tuple[Any, ...]) -> dict[str, Any]:
        with self._conn.transaction():
            self._conn.execute(
                "SELECT set_config('app.tenant_id',%s,true)", (self._tenant_id,)
            )
            row = self._conn.execute(query, params).fetchone()
        if not row:
            raise InvestigationStoreError("investigation store returned no result")
        payload = row[0]
        if isinstance(payload, str):
            payload = json.loads(payload)
        if not isinstance(payload, dict):
            raise InvestigationStoreError("investigation store returned invalid result")
        return payload


def _is_hash(value: str) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_source_refs(refs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(refs, list) or len(refs) > 64:
        raise InvestigationStoreError("invalid source references")
    result: list[dict[str, Any]] = []
    for ref in refs:
        if not isinstance(ref, dict) or set(ref) != {"source_id", "revision", "field"}:
            raise InvestigationStoreError("invalid source reference shape")
        if (
            not isinstance(ref["source_id"], str)
            or not 1 <= len(ref["source_id"]) <= 256
            or type(ref["revision"]) is not int
            or ref["revision"] < 1
            or not isinstance(ref["field"], str)
            or not 1 <= len(ref["field"]) <= 256
        ):
            raise InvestigationStoreError("invalid source reference value")
        result.append(dict(ref))
    return result


def _validate_typed_output(output: dict[str, Any]) -> dict[str, Any]:
    allowed = {
        "claim_type",
        "claim",
        "epistemic_status",
        "verification_status",
        "recommended_action",
        "unknowns",
    }
    if not isinstance(output, dict) or not set(output) <= allowed:
        raise InvestigationStoreError("invalid typed output shape")
    result = dict(output)
    if "claim_type" in result and (
        not isinstance(result["claim_type"], str)
        or result["claim_type"] != "EVIDENCE_BINDING_MISMATCH"
    ):
        raise InvestigationStoreError("invalid claim type")
    if "claim" in result and (
        not isinstance(result["claim"], str) or not 1 <= len(result["claim"]) <= 4096
    ):
        raise InvestigationStoreError("invalid claim")
    if "epistemic_status" in result and (
        not isinstance(result["epistemic_status"], str)
        or result["epistemic_status"] != "OBSERVED"
    ):
        raise InvestigationStoreError("invalid epistemic status")
    if "verification_status" in result and (
        not isinstance(result["verification_status"], str)
        or result["verification_status"]
        not in {
            "PENDING",
            "SUPPORTED",
            "UNSUPPORTED",
            "CONFLICTING",
            "UNAVAILABLE",
            "STALE",
        }
    ):
        raise InvestigationStoreError("invalid verification status")
    if "recommended_action" in result and (
        not isinstance(result["recommended_action"], str)
        or result["recommended_action"] != "REQUEST_CLARIFICATION"
    ):
        raise InvestigationStoreError("invalid recommended action")
    if "unknowns" in result:
        if not isinstance(result["unknowns"], list) or len(result["unknowns"]) > 32 or not all(
            isinstance(item, str) and 1 <= len(item) <= 512 for item in result["unknowns"]
        ):
            raise InvestigationStoreError("invalid unknowns")
        result["unknowns"] = list(result["unknowns"])
    return result


def _finding_refs(finding: Finding | None) -> list[dict[str, Any]]:
    if finding is None:
        return []
    return [
        {"source_id": source_id, "revision": revision, "field": field}
        for source_id, revision, field in finding.source_refs
    ]


def _finding_output(finding: Finding | None) -> dict[str, Any]:
    if finding is None:
        return {}
    return {
        "claim_type": finding.claim_type,
        "claim": finding.claim,
        "epistemic_status": finding.epistemic_status,
        "verification_status": finding.verification_status,
        "recommended_action": finding.recommended_action,
        "unknowns": list(finding.unknowns),
    }


def _finish_status(result: AgentRun) -> Literal[
    "COMPLETED", "PARTIAL", "ABSTAINED", "FAILED", "CANCELLED", "TIMED_OUT", "STALE"
]:
    if result.status == "COMPLETED":
        return "COMPLETED"
    if result.status == "STALE":
        return "STALE"
    if result.status == "ABSTAINED":
        return "ABSTAINED"
    return "FAILED"
