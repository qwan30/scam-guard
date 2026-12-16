"""A7.1a access-vector oracle and A7.2b deletion barrier model."""

from . import encoded, machine

ROLES = [
    machine.U,
    machine.A,
    machine.R,
    machine.M,
    machine.P,
    machine.L,
    "ADMIN",
    "PARTNER",
    "SERVICE_IDENTITY",
]
POLICY = {
    "postgres": ("tenant scoped PK/FK, forced RLS, SET LOCAL and reset", "read write"),
    "redis": ("tenant/resource/purpose/version/epoch, no wildcard", "read write"),
    "neo4j": ("tenant filter every path and endpoint before expansion", "read write"),
    "objects": ("scoped upload and gateway read per revision", "read write"),
    "retrieval": ("prefilter before ranking or deny", "read write"),
    "kafka": (
        "authenticated producer, key and payload tenant must agree",
        "read write",
    ),
    "replay": ("isolated credential and namespace, no live effects", "read replay"),
    "checkpoint": (
        "tenant/case/run/snapshot/revision scope verified again",
        "read write resume",
    ),
    "registry": ("approved version and allowed tenant", "read write"),
    "logs": ("restricted sanitized pseudonym only", "read write"),
    "export": ("reauthorize generation and delivery", "read write export"),
    "backup": ("isolated restore behind journal and reconciliation", "restore"),
}
RETENTION = {
    "raw": ("7d", "DELETE", "objects versions quarantine temp"),
    "extraction": ("30d", "DELETE", "ocr spans results"),
    "retrieval": ("source", "DELETE", "fts vectors chunks cache"),
    "projection": ("source", "REBUILD", "graph features snapshots"),
    "agent": (
        "min(30d,source)",
        "DELETE",
        "brief checkpoint prompt trace export provider",
    ),
    "nonfinancial": (
        "90d",
        "RETAIN_MINIMAL",
        "audit reports appeals incidents reasons",
    ),
    "financial": (
        "ledger",
        "RETAIN_MINIMAL",
        "posting receipt authorization operation reconciliation",
    ),
    "training": (
        "30d evidence or synthetic reset",
        "INVALIDATE",
        "parquet labels dataset model",
    ),
    "transport": ("7d or financial replay horizon", "INVALIDATE", "outbox kafka dlq"),
    "backup": ("7d", "BACKUP_PENDING", "backup snapshot replica"),
}
OPS = ["read", "write", "resume", "replay", "export", "restore"]


def inventory():
    return {
        name: dict(
            retention=ttl,
            action=action,
            artifacts=items.split(),
            owner="WP12" if name == "financial" else "WP14",
            proof="scoped lookup, checksum and journal watermark",
        )
        for name, (ttl, action, items) in RETENTION.items()
    }


def access(plane, op, identity, resource, revoked):
    if plane not in POLICY or op not in POLICY[plane][1].split():
        return False
    if identity.get("role") != "SERVICE_IDENTITY" or identity.get("capability") != (
        plane,
        op,
    ):
        return False
    if any(
        not resource.get(k) or identity.get(k) != resource[k]
        for k in ("tenant", "scope", "purpose", "id", "epoch", "revision")
    ):
        return False
    if (resource["tenant"], resource["id"], resource["revision"]) in revoked:
        return False
    if plane == "replay" and identity.get("namespace") != "replay":
        return False
    if plane == "backup" and not (
        identity.get("isolated")
        and identity.get("journal_applied")
        and identity.get("reconciled")
    ):
        return False
    return True


def matrix():
    return {
        plane: {
            "control": rule,
            "direct_access": {
                role: {
                    op: (
                        "scoped" if role == machine.S and op in ops.split() else "deny"
                    )
                    for op in OPS
                }
                for role in ROLES
            },
        }
        for plane, (rule, ops) in POLICY.items()
    }


def host_access(identity, resource, scope):
    return (
        identity.get("role") == "PARTNER"
        and identity.get("active") is True
        and scope in {"assess", "feedback"}
        and scope in identity.get("scopes", ())
        and all(
            identity.get(k) and identity[k] == resource.get(k)
            for k in ("tenant", "client")
        )
    )


def receipt(caller, record):
    if not caller.get("active") or any(
        not caller.get(k) or caller[k] != record[k] for k in ("tenant", "principal")
    ):
        return None
    result = {key: record[key] for key in ("id", "version", "status", "updated_at")}
    code = {
        "PARTIAL": "PURGE_PENDING",
        "BLOCKED": "REVIEW_REQUIRED",
        "COMPLETED_ONLINE": "BACKUP_PENDING",
    }.get(record["status"])
    return result | dict(
        exception_code=code,
        eligible_completion_at=(
            record["backup_expires_at"] if code == "BACKUP_PENDING" else None
        ),
    )


def deletion_status(proofs, backup_expired):
    expected = {
        (name, item)
        for name, policy in inventory().items()
        if name != "backup"
        for item in policy["artifacts"]
    }
    if not expected.issubset(proofs):
        return "PARTIAL"
    return "COMPLETED" if backup_expired else "COMPLETED_ONLINE"


def exercise():
    resource = dict(
        tenant="tenant_a",
        scope="case",
        purpose="investigate",
        id="same",
        epoch=2,
        revision=1,
    )
    for plane, config in matrix().items():
        for role, rights in config["direct_access"].items():
            for op, verdict in rights.items():
                caller = resource | dict(
                    role=role,
                    capability=(plane, op),
                    namespace="replay",
                    journal_applied=True,
                    isolated=True,
                    reconciled=True,
                )
                assert access(plane, op, caller, resource, set()) == (
                    verdict == "scoped"
                )
                for key in resource:
                    assert not access(
                        plane, op, caller, resource | {key: "other"}, set()
                    )
                assert not access(
                    plane, op, caller, resource, {("tenant_a", "same", 1)}
                )
                for k in ("isolated", "journal_applied", "reconciled"):
                    if plane == "backup":
                        assert not access(
                            plane, op, caller | {k: False}, resource, set()
                        )
                if plane == "replay":
                    assert not access(
                        plane, op, caller | {"namespace": "live"}, resource, set()
                    )
    completed = {
        (name, item)
        for name, policy in inventory().items()
        for item in policy["artifacts"]
    }
    assert deletion_status(completed - {("agent", "checkpoint")}, True) == "PARTIAL"
    assert deletion_status(completed, False) == "COMPLETED_ONLINE"
    assert deletion_status(completed, True) == "COMPLETED"
    owner = {"tenant": "a", "principal": "u", "active": True}
    record = owner | dict(
        id="req",
        version=2,
        status="PARTIAL",
        updated_at="2026-12-01T00:00:00Z",
        content="removed",
    )
    assert "content" not in receipt(owner, record)
    for changed in (dict(tenant="b"), dict(principal="v"), dict(active=False)):
        assert receipt(owner | changed, record) is None


def outputs():
    return {
        "contracts/fixtures/store-roles.json": encoded(matrix()),
        "contracts/fixtures/tenant-cases.json": encoded(
            {
                "same_id": "same",
                "tenants": ["tenant_a", "tenant_b"],
                "denied": [
                    "missing scope",
                    "foreign tenant",
                    "changed purpose",
                    "wrong revision",
                    "revoked at read",
                    "revoked at publish",
                    "restore before journal",
                ],
                "operations": OPS,
            }
        ),
        "contracts/privacy/retention.json": encoded(inventory()),
    }
