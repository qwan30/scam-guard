"""Executable command catalogue. Facts come from trusted adapters, never from request bodies."""

import itertools
import json
import re
from pathlib import Path

import yaml

from . import encoded

FACTS = {
    "G01": "owner destination amount currency unique_reference",
    "G02": "lease revision deadline",
    "G03": "lease envelope epochs controls deadline",
    "G04": "owner exact_intent epochs controls confirmed deadline nonce funds ledger grant",
    "G05": "distinct_approver held exact_intent waivable deadline",
    "G06": "cancel_authority unposted",
    "G07": "deadline_reached",
    "G08": "assigned reason independent_when_required",
    "G09": "new_evidence distinct_approver",
    "G10": "consent source_revision scan_policy",
    "G11": "retention_policy access_fence",
    "G12": "report_scope provenance",
    "G13": "checksum_match prerequisites",
    "G14": "source_revision reason authority_fence",
    "G15": "scope evidence",
    "G16": "owner purpose request_revision",
    "G17": "lease scope snapshot budget deadline",
    "G18": "owner_or_reviewer reference independent_when_required",
    "G19": "no_post failure_recorded",
    "G20": "scope dedup",
}
EXTRA = {
    "transfer_intent.bind_evidence": "owner exact_intent owner_epoch",
    "transfer_intent.revoke_evidence": "owner exact_intent owner_epoch",
    "deletion_request.online_complete": "online_verified",
    "transfer_intent.record_step_up_or_warn_ack": "owner exact_intent nonce challenge",
    "transfer_intent.evaluate_hold": "durable_case",
    "transfer_intent.evaluate_retry": "lease revision envelope",
    "transfer_intent.review_deny": "distinct_approver exact_intent deadline epochs",
    "review_request.approve": "distinct_approver exact_intent deadline",
    "reconciliation.approve": "distinct_approver",
    "reconciliation.validate_reconciled": "known_outcome balanced",
    "correction.apply": "distinct_approver",
    "correction.close": "complete_lineage watermarks",
    "deletion_request.complete": "online_verified backup_expired",
    "evidence_binding.verify": "exact_intent owner_epoch",
    "report.verify": "independent_review",
    "investigation_run.complete": "verified",
    "investigation_run.publish_partial": "verified",
}
S, U, A, R, M, P, L = (
    "SERVICE_IDENTITY",
    "CONSUMER",
    "ANALYST",
    "REVIEWER",
    "RISK_ENGINEER",
    "RISK_APPROVER",
    "LAB_OPERATOR",
)
ROLE = {
    U: "transfer_intent.create transfer_intent.record_step_up_or_warn_ack transfer_intent.bind_evidence transfer_intent.revoke_evidence transfer_intent.confirm_and_post transfer_intent.cancel evidence.initiate evidence.complete_upload report.submit evidence_request.fulfill evidence_request.decline incident.submit appeal.submit notification.ack scam_check.submit scam_check.cancel deletion_request.receive recipient_verification.request consent.grant consent.withdraw",
    A: "case.assign case.begin case.submit_review case.revise_members_or_evidence review_request.open review_request.propose evidence_request.request evidence_request.cancel report.triage incident.triage incident.investigate incident.request_action incident.record_outcome investigation_run.enqueue group.revise export.enqueue finding.review membership.add membership.remove",
    R: "case.request_more case.resolve case.dismiss case.inconclusive case.reopen report.verify report.reject report.inconclusive report.revoke review_request.approve review_request.reject_proposal transfer_intent.review_deny appeal.assign appeal.review appeal.uphold appeal.overturn appeal.inconclusive correction.apply reconciliation.approve risk_tag.verify identity_link.verify",
    M: "policy.draft agent_registry.draft model.train policy.evaluate",
    L: "experiment.enqueue scenario.enqueue benchmark.enqueue ingestion.enqueue",
    "ADMIN": "integration_client.create integration_client.rotate integration_client.revoke correction.detect reconciliation_run.enqueue",
    "PARTNER": "assessment.create outcome.submit",
}
MULTI = {
    "transfer_intent.start_evaluation": [U, S],
    "evidence.delete_or_expire": [U, S],
    "investigation_run.cancel": [A, S],
    "case.assign": [A, S],
    "review_request.open": [A, S],
}
JOBS = "experiment scenario benchmark ingestion export reconciliation_run".split()


def roles(agg, cmd):
    key = agg + "." + cmd
    if key == "finding.review":
        return [R]
    if key == "reconciliation.propose":
        return [A]
    if key == "outcome.adjudicate":
        return [R]
    if key in MULTI:
        return MULTI[key]
    if agg in ("model", "policy", "agent_registry") and cmd in (
        "approve",
        "canary",
        "activate",
        "rollback",
        "retire",
    ):
        return [P]
    return [next((r for r, names in ROLE.items() if key in names.split()), S)]


def extras():
    def item(cmd, src, dst, guard, status=200):
        return [cmd, src.split(), dst, guard, [], None, status, "R"]

    out = {
        "risk": [item("evaluate", "-", "ASSESSED", "G20")],
        "recipient_verification": [item("request", "-", "RECORDED", "G20", 201)],
        "assessment": [item("create", "-", "ADVISORY", "G20", 201)],
        "outcome": [
            item("submit", "-", "UNVERIFIED", "G20", 201),
            item("adjudicate", "UNVERIFIED", "ADJUDICATED", "G12"),
        ],
        "group": [
            item("create", "-", "ACTIVE", "G08", 201),
            item("revise", "ACTIVE", "=", "G08"),
        ],
        "finding": [
            item("publish", "-", "VERIFIED", "G17"),
            item("review", "VERIFIED", "REVIEWED", "G08"),
            item("invalidate", "REVIEWED VERIFIED", "STALE", "G14"),
        ],
        "membership": [
            item("add", "-", "ACTIVE", "G08", 201),
            item("remove", "ACTIVE", "REMOVED", "G08"),
        ],
        "consent": [
            item("grant", "-", "ACTIVE", "G20", 201),
            item("withdraw", "ACTIVE", "WITHDRAWN", "G11"),
        ],
        "integration_client": [
            item("create", "-", "ACTIVE", "G20", 201),
            item("rotate", "ACTIVE", "=", "G20"),
            item("revoke", "ACTIVE", "REVOKED", "G14"),
        ],
        "intervention": [
            item("open", "-", "PENDING", "G03"),
            item("complete", "PENDING", "COMPLETED", "G03"),
            item("expire", "PENDING", "EXPIRED", "G07"),
            item("revoke", "PENDING COMPLETED", "REVOKED", "G14"),
        ],
    }
    for name in ("risk_tag", "identity_link"):
        out[name] = [
            item("propose", "-", "CANDIDATE", "G12"),
            item("verify", "CANDIDATE", "VERIFIED", "G12"),
            item("revoke", "CANDIDATE VERIFIED", "REVOKED", "G14"),
            item("expire", "CANDIDATE VERIFIED", "EXPIRED", "G07"),
        ]
    for name in JOBS:
        out[name] = [
            item("enqueue", "-", "QUEUED", "G20", 202),
            item("start", "QUEUED", "RUNNING", "G20"),
            item("finish", "RUNNING", "COMPLETED", "G20"),
            item("fail", "RUNNING QUEUED", "FAILED", "G20"),
            item("cancel", "RUNNING QUEUED", "CANCELLED", "G20"),
            item("retry", "FAILED", "QUEUED", "G20", 202),
        ]
    for name, items in out.items():
        for row in items:
            row[4] = ["authority", name]
            row[5] = (
                "risk.tag.changed.v1" if name == "risk_tag" else name + ".status.v1"
            )
    return out


def registry():
    spec = Path("SPEC.md").read_text(encoding="utf8")
    seed = yaml.safe_load(
        re.search(r"```yaml\n(schema_version: 1\ncolumns: .*?)```", spec, re.S)[1]
    )
    cols = seed.pop("columns")
    seed.pop("schema_version")
    rows = {}
    for agg, items in (seed | extras()).items():
        for item in items:
            row = dict(zip(cols, item, strict=True))
            cmd = row["command"]
            key = agg + "." + cmd
            if key in rows:
                raise ValueError(key)
            row.update(
                aggregate=agg,
                roles=roles(agg, cmd),
                errors=[403, 409, 412, 428],
                order="A1.5a",
            )
            row["facts"] = requirements(row)
            rows[key] = row
    invalidate = rows["transfer_intent.invalidate_decision"]
    for command in ("bind_evidence", "revoke_evidence"):
        row = rows["transfer_intent." + command]
        row["destinations"] = dict.fromkeys(invalidate["from"], invalidate["to"])
        row["locks"].append("authorization")
        row["effects"] = [
            "increment_intent_version",
            "invalidate_grant",
            "clear_decision",
            "preserve_hold_deadline",
            "invalidate_review",
            "invalidate_lease",
        ]
        if command == "revoke_evidence":
            row["effects"].append("request_deletion")
        row["on_invalidate"] = {
            "command": "transfer_intent.invalidate_decision",
            "event": invalidate["event"],
        }
    return rows


def requirements(row):
    cmd, agg = row["command"], row["aggregate"]
    facts = FACTS[row["guard"]].split()
    if agg == "investigation_run" and cmd in ("fail", "cancel", "timeout", "stale"):
        return ["lease", cmd + "_predicate"]
    if row["guard"] == "G13":
        if cmd == "approve":
            facts.append("distinct_approver")
        if cmd in ("activate", "canary", "rollback"):
            facts.extend(["approved_digest", "compatible"])
    if agg in JOBS and cmd != "enqueue":
        facts.append("job_fence")
    return facts + EXTRA.get(agg + "." + cmd, "").split()


def valid_facts(row):
    return dict.fromkeys(requirements(row), True) | {
        "actor": row["roles"][0],
        "version": True,
    }


def apply(row, state, facts):
    if facts.get("actor") not in row["roles"]:
        return "FORBIDDEN"
    if not facts.get("version"):
        return "VERSION_CONFLICT"
    if state not in row["from"]:
        return "STATE_CONFLICT"
    if not all(facts.get(k) is True for k in row["facts"]):
        return "GUARD_REJECTED"
    return destination(row, state)


def destination(row, state):
    return row.get("destinations", {}).get(
        state, state if row["to"] == "=" else row["to"]
    )


def activate(row, state, facts, active, target, approved, previous=()):
    if row["aggregate"] != "model" or row["command"] not in ("activate", "rollback"):
        raise ValueError("model pointer command required")
    current, epoch = active
    if row["command"] == "rollback" and (target == current or target not in previous):
        raise ValueError("rollback requires prior version")
    result = apply(row, state, facts | {"approved_digest": target in approved})
    if result != row["to"]:
        raise ValueError(result)
    return target, epoch + 1


def matrix(rows):
    for name, row in rows.items():
        family = [r for r in rows.values() if r["aggregate"] == row["aggregate"]]
        states = {s for r in family for s in r["from"] + [r["to"]]} - {"="}
        for state in sorted(states):
            dest = destination(row, state)
            yield name, state, dest if state in row["from"] else "STATE_CONFLICT"


def validate(rows):
    if rows != registry():
        raise ValueError("missing or divergent command")
    for name, row in rows.items():
        if (
            not row["locks"]
            or not row["event"]
            or not row["facts"]
            or row["replay"] != "R"
        ):
            raise ValueError(name)
        if row["guard"] not in FACTS or not row["roles"]:
            raise ValueError(name)


def adapters(rows, spec=None):
    plan = json.loads(Path("alpha/operations.json").read_text(encoding="utf8"))
    if spec is None:
        spec = yaml.safe_load(
            Path("contracts/openapi/openapi.yaml").read_text(encoding="utf8")
        )
    http = {}
    for path, operations in spec["paths"].items():
        for method, op in operations.items():
            if method not in ("post", "put", "patch", "delete"):
                continue
            key = op.get("x-command")
            if key not in rows:
                raise ValueError((path, key))
            if str(rows[key]["success"]) not in {str(c) for c in op["responses"]}:
                raise ValueError(("HTTP result", key, rows[key]["success"]))
            if op.get("x-role") not in rows[key]["roles"]:
                raise ValueError(("actor", key, op.get("x-role")))
            http[method.upper() + " " + path] = key
    if plan["http"] != http or set(http.values()) | set(plan["internal"]) != set(rows):
        raise ValueError("operation inventory mismatch")
    internal = {
        key: {
            "identity": row["roles"],
            "command": key,
            "adapter": "worker" if S in row["roles"] else "domain",
            "operation_id": "tenant/principal/command/resource/revision",
        }
        for key, row in rows.items()
        if key in plan["internal"]
    }
    return {"http": http, "internal": internal}


def check_bindings(rows, bindings):
    found = set(bindings["http"].values()) | set(bindings["internal"])
    if found != set(rows) or bindings != adapters(rows):
        raise ValueError("unbound command, worker or operation")


def race_suite():
    rows = registry()
    for rival in ("cancel", "expire", "invalidate_decision", "revoke_evidence"):
        for order in itertools.permutations(("confirm_and_post", rival)):
            state, version, postings = "ALLOW_READY", 1, 0
            for cmd in order:
                row = rows["transfer_intent." + cmd]
                outcome = apply(
                    row, state, valid_facts(row) | {"version": version == 1}
                )
                if version == 1:
                    state = outcome
                    version += 1
                    postings += int(state == "POSTED")
                else:
                    assert outcome == "VERSION_CONFLICT"
            assert postings == int(order[0] == "confirm_and_post")
    hold = rows["transfer_intent.approve_release_and_reevaluate"]
    assert apply(hold, "HELD", valid_facts(hold)) == "EVALUATING"
    for fact in ("deadline", "distinct_approver", "exact_intent"):
        assert (
            apply(hold, "HELD", valid_facts(hold) | {fact: False}) == "GUARD_REJECTED"
        )


def outputs():
    rows = registry()
    validate(rows)
    bindings = adapters(rows)
    return {
        "contracts/state-machines/transitions.yaml": yaml.safe_dump(
            rows, sort_keys=True, width=120
        ),
        "contracts/state-machines/adapters.json": encoded(bindings),
        "contracts/fixtures/transitions.csv": "command,from,expected\n"
        + "".join(",".join(case) + "\n" for case in matrix(rows)),
    }
