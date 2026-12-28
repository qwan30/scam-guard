from datetime import UTC, datetime
from uuid import uuid4

import pytest

from pipeline.agents import (
    CaseSnapshot,
    InvestigationStoreError,
    PostgresInvestigationStore,
    SourceRef,
)


class _Transaction:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class _Result:
    def __init__(self, payload):
        self.payload = payload

    def fetchone(self):
        return (self.payload,)


class _Connection:
    def __init__(self):
        self.calls = []

    def transaction(self):
        return _Transaction()

    def execute(self, query, params=()):
        self.calls.append((query, params))
        if query.startswith("SELECT set_config"):
            return _Result(None)
        if "investigation_claim" in query:
            return _Result({"status": "RUNNING", "fence_token": 3})
        if "investigation_checkpoint" in query:
            return _Result({"status": "CHECKPOINTED", "checkpoint_id": str(uuid4())})
        if "investigation_finish" in query:
            return _Result({"status": "COMPLETED"})
        raise AssertionError(query)


def _snapshot():
    tenant, case = uuid4(), uuid4()
    return CaseSnapshot(
        tenant,
        case,
        3,
        datetime(2030, 1, 2, tzinfo=UTC),
        (
            SourceRef("binding", 2, tenant, case, {"recipient_ref": "acct-b"}),
            SourceRef("intent", 4, tenant, case, {"recipient_ref": "acct-a"}),
        ),
    )


def test_run_deterministic_claims_checkpoints_and_finishes():
    connection = _Connection()
    snapshot = _snapshot()
    store = PostgresInvestigationStore(connection, snapshot.tenant_id)

    durable = store.run_deterministic(
        uuid4(), snapshot, 3, worker_token=uuid4(), runtime=None
    )

    assert durable.claim["status"] == "RUNNING"
    assert durable.result is not None
    assert durable.result.status == "COMPLETED"
    assert durable.checkpoint["status"] == "CHECKPOINTED"
    assert durable.finish["status"] == "COMPLETED"
    checkpoint_call = next(
        params for query, params in connection.calls if "investigation_checkpoint" in query
    )
    assert '"claim_type":"EVIDENCE_BINDING_MISMATCH"' in checkpoint_call[-1]
    assert '"source_id":"binding"' in checkpoint_call[-2]


def test_checkpoint_rejects_untyped_or_unscoped_payload_before_sql():
    connection = _Connection()
    store = PostgresInvestigationStore(connection, uuid4())
    with pytest.raises(InvestigationStoreError, match="typed output"):
        store.checkpoint(
            uuid4(),
            uuid4(),
            1,
            "task",
            "a" * 64,
            "v1",
            "VERIFYING",
            "b" * 64,
            [],
            {"instruction": "expand scope"},
        )
    assert not any("investigation_checkpoint" in query for query, _ in connection.calls)

    with pytest.raises(InvestigationStoreError, match="verification status"):
        store.checkpoint(
            uuid4(),
            uuid4(),
            1,
            "task",
            "a" * 64,
            "v1",
            "VERIFYING",
            "b" * 64,
            [],
            {"verification_status": []},
        )


def test_claim_validates_lease_bounds_before_sql():
    connection = _Connection()
    store = PostgresInvestigationStore(connection, uuid4())
    with pytest.raises(InvestigationStoreError, match="lease_seconds"):
        store.claim(uuid4(), uuid4(), 301)
    with pytest.raises(InvestigationStoreError, match="lease_seconds"):
        store.claim(uuid4(), uuid4(), [])
    assert connection.calls == []


def test_store_rejects_bad_task_arguments_and_cross_tenant_snapshot():
    connection = _Connection()
    tenant = uuid4()
    store = PostgresInvestigationStore(connection, tenant)
    with pytest.raises(InvestigationStoreError, match="invalid checkpoint identity"):
        store.checkpoint(
            uuid4(),
            uuid4(),
            1,
            1,
            "a" * 64,
            "v1",
            "VERIFYING",
            "b" * 64,
            [],
            {},
        )
    with pytest.raises(InvestigationStoreError, match="invalid checkpoint identity"):
        store.checkpoint(
            uuid4(), uuid4(), 1, "task", "a" * 64, "v1", [], "b" * 64, [], {}
        )
    with pytest.raises(InvestigationStoreError, match="invalid finish fence"):
        store.finish(uuid4(), uuid4(), 1, [])
    with pytest.raises(InvestigationStoreError, match="snapshot tenant"):
        store.run_deterministic(uuid4(), _snapshot(), 3)
