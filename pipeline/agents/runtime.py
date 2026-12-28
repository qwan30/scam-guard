from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from hashlib import sha256
from types import MappingProxyType
from typing import Literal, Mapping
from uuid import UUID, uuid4


class InvestigationError(ValueError):
    pass


def _freeze_value(value: object) -> object:
    if isinstance(value, Mapping):
        return MappingProxyType(
            {key: _freeze_value(item) for key, item in value.items()}
        )
    if isinstance(value, list):
        return tuple(_freeze_value(item) for item in value)
    if isinstance(value, set):
        return frozenset(_freeze_value(item) for item in value)
    if isinstance(value, tuple):
        return tuple(_freeze_value(item) for item in value)
    return value


@dataclass(frozen=True, slots=True)
class SourceRef:
    source_id: str
    revision: int
    tenant_id: UUID
    case_id: UUID
    fields: Mapping[str, object]

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "fields",
            MappingProxyType(
                {key: _freeze_value(value) for key, value in self.fields.items()}
            ),
        )


@dataclass(frozen=True, slots=True)
class CaseSnapshot:
    tenant_id: UUID
    case_id: UUID
    revision: int
    as_of: datetime
    sources: tuple[SourceRef, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "sources", tuple(self.sources))
        if self.revision < 1:
            raise InvestigationError("invalid case revision")
        if any(
            source.tenant_id != self.tenant_id or source.case_id != self.case_id
            for source in self.sources
        ):
            raise InvestigationError("snapshot contains out-of-scope source")

    @property
    def manifest_hash(self) -> str:
        parts = [self.tenant_id.hex, self.case_id.hex, str(self.revision)]
        parts.extend(
            f"{source.source_id}:{source.revision}"
            for source in sorted(self.sources, key=lambda item: item.source_id)
        )
        return sha256("|".join(parts).encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class Finding:
    finding_id: str
    run_id: str
    case_id: UUID
    case_revision: int
    claim_type: Literal["EVIDENCE_BINDING_MISMATCH"]
    claim: str
    epistemic_status: Literal["OBSERVED"]
    source_refs: tuple[tuple[str, int, str], ...]
    counter_refs: tuple[tuple[str, int, str], ...] = ()
    unknowns: tuple[str, ...] = ()
    verification_status: Literal["PENDING", "SUPPORTED", "UNSUPPORTED", "STALE"] = "PENDING"
    recommended_action: Literal["REQUEST_CLARIFICATION"] = "REQUEST_CLARIFICATION"


@dataclass(frozen=True, slots=True)
class AgentRun:
    run_id: str
    tenant_id: UUID
    case_id: UUID
    case_revision: int
    route: Literal["DETERMINISTIC", "SINGLE", "MULTI"]
    snapshot_hash: str
    status: Literal["COMPLETED", "ABSTAINED", "STALE", "FAILED"]
    findings: tuple[Finding, ...]
    tool_calls: int
    verifier_version: str
    partial_reason: str | None = None


class TypedReadGateway:
    def __init__(self, snapshot: CaseSnapshot, max_reads: int = 4) -> None:
        if max_reads < 1:
            raise InvestigationError("max_reads must be positive")
        self._snapshot = snapshot
        self._max_reads = max_reads
        self._reads = 0

    @property
    def reads(self) -> int:
        return self._reads

    def _consume_read(self) -> None:
        if self._reads >= self._max_reads:
            raise InvestigationError("tool budget exhausted")
        self._reads += 1

    def get_source(self, source_id: str, revision: int) -> SourceRef:
        self._consume_read()
        for source in self._snapshot.sources:
            if source.source_id == source_id and source.revision == revision:
                return source
        raise InvestigationError("source is outside the frozen case snapshot")

    def find_source(self, source_id: str) -> SourceRef | None:
        self._consume_read()
        return next(
            (source for source in self._snapshot.sources if source.source_id == source_id),
            None,
        )


class _Verifier:
    version = "deterministic-verifier-v1"

    @staticmethod
    def verify(finding: Finding, gateway: TypedReadGateway) -> Finding:
        values = [
            gateway.get_source(source_id, revision).fields[field]
            for source_id, revision, field in finding.source_refs
        ]
        if len(values) != 2 or values[0] == values[1]:
            return replace(finding, verification_status="UNSUPPORTED")
        return replace(finding, verification_status="SUPPORTED")


class InvestigationRuntime:
    def __init__(self, max_tool_calls: int = 4) -> None:
        self._max_tool_calls = max_tool_calls
        if max_tool_calls < 2:
            raise InvestigationError("deterministic route requires two reads")

    def run(
        self,
        snapshot: CaseSnapshot,
        route: Literal["DETERMINISTIC", "SINGLE", "MULTI"],
        current_case_revision: int,
    ) -> AgentRun:
        run_id = f"run_{uuid4().hex}"
        if route != "DETERMINISTIC":
            return AgentRun(
                run_id,
                snapshot.tenant_id,
                snapshot.case_id,
                snapshot.revision,
                route,
                snapshot.manifest_hash,
                "ABSTAINED",
                (),
                0,
                _Verifier.version,
                "route is not activated",
            )
        if current_case_revision != snapshot.revision:
            return AgentRun(
                run_id,
                snapshot.tenant_id,
                snapshot.case_id,
                snapshot.revision,
                route,
                snapshot.manifest_hash,
                "STALE",
                (),
                0,
                _Verifier.version,
                "case revision changed after snapshot",
            )
        gateway = TypedReadGateway(snapshot, self._max_tool_calls)
        binding = gateway.find_source("binding")
        intent = gateway.find_source("intent")
        missing_sources = tuple(
            source_id
            for source_id, source in (("binding", binding), ("intent", intent))
            if source is None
        )
        if binding is None or intent is None:
            return AgentRun(
                run_id,
                snapshot.tenant_id,
                snapshot.case_id,
                snapshot.revision,
                route,
                snapshot.manifest_hash,
                "ABSTAINED",
                (),
                gateway.reads,
                _Verifier.version,
                f"required sources are unavailable: {', '.join(missing_sources)}",
            )
        if "recipient_ref" not in binding.fields or "recipient_ref" not in intent.fields:
            return AgentRun(
                run_id,
                snapshot.tenant_id,
                snapshot.case_id,
                snapshot.revision,
                route,
                snapshot.manifest_hash,
                "ABSTAINED",
                (),
                gateway.reads,
                _Verifier.version,
                "required recipient fields are unavailable",
            )
        if binding.fields["recipient_ref"] == intent.fields["recipient_ref"]:
            return AgentRun(
                run_id,
                snapshot.tenant_id,
                snapshot.case_id,
                snapshot.revision,
                route,
                snapshot.manifest_hash,
                "COMPLETED",
                (),
                gateway.reads,
                _Verifier.version,
            )
        finding = Finding(
            finding_id=f"find_{uuid4().hex}",
            run_id=run_id,
            case_id=snapshot.case_id,
            case_revision=snapshot.revision,
            claim_type="EVIDENCE_BINDING_MISMATCH",
            claim="The evidence recipient reference differs from the current intent.",
            epistemic_status="OBSERVED",
            source_refs=(
                ("binding", binding.revision, "recipient_ref"),
                ("intent", intent.revision, "recipient_ref"),
            ),
            unknowns=("Whether the evidence relates to a different payment",),
        )
        try:
            finding = _Verifier.verify(finding, gateway)
        except InvestigationError as error:
            return AgentRun(
                run_id,
                snapshot.tenant_id,
                snapshot.case_id,
                snapshot.revision,
                route,
                snapshot.manifest_hash,
                "ABSTAINED",
                (),
                gateway.reads,
                _Verifier.version,
                f"verification unavailable: {error}",
            )
        status: Literal["COMPLETED", "FAILED"] = (
            "COMPLETED" if finding.verification_status == "SUPPORTED" else "FAILED"
        )
        return AgentRun(
            run_id,
            snapshot.tenant_id,
            snapshot.case_id,
            snapshot.revision,
            route,
            snapshot.manifest_hash,
            status,
            (finding,),
            gateway.reads,
            _Verifier.version,
        )

