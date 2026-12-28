from datetime import UTC, datetime
from types import MappingProxyType
from uuid import uuid4

import pytest

from pipeline.agents import CaseSnapshot, InvestigationError, InvestigationRuntime, SourceRef


def snapshot(binding_recipient="acct-b", intent_recipient="acct-a"):
    tenant, case = uuid4(), uuid4()
    return CaseSnapshot(
        tenant,
        case,
        3,
        datetime(2030, 1, 2, tzinfo=UTC),
        (
            SourceRef("binding", 2, tenant, case, {"recipient_ref": binding_recipient}),
            SourceRef("intent", 4, tenant, case, {"recipient_ref": intent_recipient}),
        ),
    )


def test_deterministic_route_verifies_mismatch_with_scoped_sources():
    result = InvestigationRuntime().run(snapshot(), "DETERMINISTIC", 3)

    assert result.status == "COMPLETED"
    assert result.tool_calls == 4
    assert result.findings[0].verification_status == "SUPPORTED"
    assert result.findings[0].case_id == result.case_id


def test_matching_recipients_complete_without_finding():
    result = InvestigationRuntime().run(snapshot("acct-a", "acct-a"), "DETERMINISTIC", 3)

    assert result.status == "COMPLETED"
    assert result.findings == ()


def test_unactivated_routes_abstain_without_tool_calls():
    result = InvestigationRuntime().run(snapshot(), "MULTI", 3)

    assert result.status == "ABSTAINED"
    assert result.tool_calls == 0
    assert result.partial_reason == "route is not activated"


def test_changed_case_revision_marks_run_stale():
    result = InvestigationRuntime().run(snapshot(), "DETERMINISTIC", 4)

    assert result.status == "STALE"
    assert result.findings == ()


def test_snapshot_rejects_cross_scope_source():
    tenant, case = uuid4(), uuid4()
    with pytest.raises(InvestigationError, match="out-of-scope"):
        CaseSnapshot(
            tenant,
            case,
            1,
            datetime(2030, 1, 2, tzinfo=UTC),
            (SourceRef("intent", 1, uuid4(), case, {}),),
        )


def test_tool_budget_is_hard():
    with pytest.raises(InvestigationError, match="two reads"):
        InvestigationRuntime(max_tool_calls=1)


def test_snapshot_freezes_source_fields():
    tenant, case = uuid4(), uuid4()
    fields = {"recipient_ref": "acct-a", "metadata": {"channel": "sms"}}
    source = SourceRef("intent", 1, tenant, case, fields)
    snapshot_value = CaseSnapshot(
        tenant,
        case,
        1,
        datetime(2030, 1, 2, tzinfo=UTC),
        (source,),
    )

    fields["recipient_ref"] = "acct-b"
    fields["metadata"]["channel"] = "email"

    assert snapshot_value.sources[0].fields["recipient_ref"] == "acct-a"
    assert snapshot_value.sources[0].fields["metadata"]["channel"] == "sms"


def test_missing_required_source_abstains_for_manual_review():
    tenant, case = uuid4(), uuid4()
    snapshot_value = CaseSnapshot(
        tenant,
        case,
        1,
        datetime(2030, 1, 2, tzinfo=UTC),
        (SourceRef("binding", 1, tenant, case, {"recipient_ref": "acct-a"}),),
    )

    result = InvestigationRuntime().run(snapshot_value, "DETERMINISTIC", 1)

    assert result.status == "ABSTAINED"
    assert result.findings == ()
    assert result.tool_calls == 2
    assert result.partial_reason == "required sources are unavailable: intent"


def test_snapshot_normalizes_source_sequence():
    tenant, case = uuid4(), uuid4()
    sources = [SourceRef("intent", 1, tenant, case, {})]
    snapshot_value = CaseSnapshot(
        tenant,
        case,
        1,
        datetime(2030, 1, 2, tzinfo=UTC),
        sources,
    )
    original_hash = snapshot_value.manifest_hash

    sources.append(SourceRef("binding", 1, tenant, case, {}))

    assert len(snapshot_value.sources) == 1
    assert snapshot_value.manifest_hash == original_hash


def test_snapshot_freezes_generic_nested_mappings():
    tenant, case = uuid4(), uuid4()
    nested = {"channel": "sms"}
    source = SourceRef(
        "intent",
        1,
        tenant,
        case,
        {"metadata": MappingProxyType(nested)},
    )

    nested["channel"] = "email"

    assert source.fields["metadata"]["channel"] == "sms"


def test_read_budget_accounts_for_sources_and_verification():
    matching = InvestigationRuntime(max_tool_calls=2).run(
        snapshot("acct-a", "acct-a"), "DETERMINISTIC", 3
    )
    mismatch = InvestigationRuntime(max_tool_calls=2).run(
        snapshot(), "DETERMINISTIC", 3
    )

    assert matching.status == "COMPLETED"
    assert matching.tool_calls == 2
    assert mismatch.status == "ABSTAINED"
    assert mismatch.tool_calls == 2
    assert mismatch.partial_reason == "verification unavailable: tool budget exhausted"
