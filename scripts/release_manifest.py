"""Validate the sandbox release manifest before any release gate runs."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "deploy" / "sandbox" / "release-manifest.json"
PRODUCTION_MANIFEST_PATH = ROOT / "deploy" / "production" / "release-manifest.json"
ROOT_RESOLVED = ROOT.resolve()
STATUSES = {
    "not_started",
    "partial",
    "sandbox_verified",
    "runbook_ready",
    "pass",
    "blocked",
}
REQUIRED_OPERATIONS = {
    "session_rotation",
    "telemetry",
    "slo",
    "backup_restore",
    "rollback",
    "docker_integration",
}


def repository_path(value):
    if not isinstance(value, str) or not value or Path(value).is_absolute():
        return None
    candidate = (ROOT / value).resolve()
    try:
        candidate.relative_to(ROOT_RESOLVED)
    except ValueError:
        return None
    return candidate


def repository_file(value):
    candidate = repository_path(value)
    return candidate if candidate is not None and candidate.is_file() else None


def validate(
    manifest: dict,
    *,
    api_version: str = "scamguard.sandbox/v1",
    scope: str = "synthetic-sandbox",
) -> tuple[str, ...]:
    errors = []
    if manifest.get("api_version") != api_version:
        errors.append(f"api_version must be {api_version}")
    if manifest.get("kind") != "ReleaseManifest":
        errors.append("kind must be ReleaseManifest")
    release = manifest.get("release")
    if not isinstance(release, dict):
        errors.append("release must be an object")
    else:
        if release.get("scope") != scope:
            errors.append(f"release.scope must be {scope}")
        if release.get("status") not in {"blocked", "ready"}:
            errors.append("release.status must be blocked or ready")
        source_commit = release.get("source_commit")
        if not source_commit:
            errors.append("release.source_commit is required")
        elif not (
            source_commit == "filled-by-ci"
            or re.fullmatch(r"[0-9a-f]{40}", source_commit)
        ):
            errors.append(
                "release.source_commit must be a 40-character commit or filled-by-ci"
            )
        if release.get("status") == "ready":
            if not re.fullmatch(r"[0-9a-f]{40}", str(source_commit)):
                errors.append("release.source_commit must be bound before ready")
            if any(
                isinstance(value, str) and "filled-by-" in value
                for value in _walk_values(manifest)
            ):
                errors.append("ready manifest cannot contain filled-by placeholders")
    components = manifest.get("components")
    if not isinstance(components, dict) or not components:
        errors.append("components must be a non-empty object")
    else:
        for name, component in components.items():
            if (
                not isinstance(component, dict)
                or repository_path(component.get("artifact")) is None
            ):
                errors.append(f"components.{name}.artifact is required")
    gate = manifest.get("dependency_gate")
    if not isinstance(gate, dict):
        errors.append("dependency_gate must be an object")
    else:
        for field in ("command", "policy", "runbook"):
            if not gate.get(field):
                errors.append(f"dependency_gate.{field} is required")
        if (
            gate.get("scan_scope")
            != "recursive repository source scan; checked-in manifests are required"
        ):
            errors.append(
                "dependency_gate.scan_scope must require a recursive repository source scan"
            )
        required = set(gate.get("required_exception_fields", []))
        missing = {
            "owner",
            "mitigation",
            "expires",
            "recheck_after",
            "last_scan",
        } - required
        if missing:
            errors.append(
                "dependency_gate.required_exception_fields missing "
                + ", ".join(sorted(missing))
            )
        if gate.get("policy") and repository_file(gate["policy"]) is None:
            errors.append(f"dependency_gate.policy does not exist: {gate['policy']}")
        if gate.get("runbook") and repository_file(gate["runbook"]) is None:
            errors.append(f"dependency_gate.runbook does not exist: {gate['runbook']}")
    operations = manifest.get("operations")
    if not isinstance(operations, dict):
        errors.append("operations must be an object")
    else:
        missing_operations = REQUIRED_OPERATIONS - set(operations)
        for operation in sorted(missing_operations):
            errors.append(f"operations.{operation} is required")
        if (
            isinstance(release, dict)
            and release.get("status") == "ready"
            and any(
                not isinstance(operation, dict) or operation.get("status") != "pass"
                for operation in operations.values()
            )
        ):
            errors.append("ready manifest requires every operation to have status pass")
        for name, operation in operations.items():
            if not isinstance(operation, dict):
                errors.append(f"operations.{name} must be an object")
                continue
            if operation.get("status") not in STATUSES:
                errors.append(f"operations.{name}.status is invalid")
            evidence = operation.get("evidence")
            if not evidence:
                errors.append(f"operations.{name}.evidence is required")
            elif not isinstance(evidence, list):
                errors.append(f"operations.{name}.evidence must be a list")
            else:
                for path in evidence:
                    if repository_file(path) is None:
                        errors.append(
                            f"operations.{name}.evidence does not exist: {path}"
                        )
    if api_version == "scamguard.production/v1":
        deployment = manifest.get("deployment")
        required = (
            "platform",
            "core",
            "protect",
            "database",
            "health_checks",
            "rollback_target",
            "observability",
            "backup_policy",
            "identity_policy",
        )
        if not isinstance(deployment, dict):
            errors.append("deployment must be an object")
        else:
            for field in required:
                if not deployment.get(field):
                    errors.append(f"deployment.{field} is required")
            for field in ("observability", "backup_policy", "identity_policy"):
                if repository_file(deployment.get(field)) is None:
                    errors.append(f"deployment.{field} does not exist")
    return tuple(errors)


def _walk_values(value):
    if isinstance(value, dict):
        for child in value.values():
            yield from _walk_values(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_values(child)
    else:
        yield value


def validate_production_artifacts(
    manifest: dict, *, require_ready: bool = False
) -> tuple[str, ...]:
    errors = []
    deployment = manifest.get("deployment", {})
    for field, kind in (
        ("observability", "ObservabilityCandidate"),
        ("backup_policy", "BackupPolicyCandidate"),
        ("identity_policy", "IdentityPolicyCandidate"),
    ):
        path = repository_file(deployment.get(field))
        if path is None:
            continue
        try:
            candidate = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as error:
            errors.append(f"deployment.{field} is invalid YAML: {error}")
            continue
        if not isinstance(candidate, dict):
            errors.append(f"deployment.{field} must contain an object")
            continue
        if candidate.get("api_version") != "scamguard.production/v1":
            errors.append(f"deployment.{field} has an invalid api_version")
        if candidate.get("kind") != kind:
            errors.append(f"deployment.{field} has an invalid kind")
        if candidate.get("status") not in {"blocked", "ready"}:
            errors.append(f"deployment.{field} has an invalid status")
        elif require_ready and candidate.get("status") != "ready":
            errors.append(f"deployment.{field} must be ready for release")
        if field == "observability":
            alerts = candidate.get("alerts")
            if not isinstance(alerts, list) or not alerts:
                errors.append("deployment.observability.alerts is required")
            else:
                for alert in alerts:
                    if not isinstance(alert, dict) or any(
                        not alert.get(key)
                        for key in (
                            "owner",
                            "expression",
                            "runbook",
                            "notification_destination",
                        )
                    ):
                        errors.append(
                            "deployment.observability alerts require owner, expression, runbook and notification_destination"
                        )
                    elif repository_file(alert["runbook"]) is None:
                        errors.append(
                            f"deployment.observability alert runbook does not exist: {alert['runbook']}"
                        )
        elif field == "backup_policy":
            targets = candidate.get("targets", {})
            checks = candidate.get("verification", {}).get("required_checks", [])
            if targets.get("rpo_minutes") != 15 or targets.get("rto_minutes") != 30:
                errors.append(
                    "deployment.backup_policy must define RPO 15 and RTO 30 minutes"
                )
            if "backup expiry" not in checks:
                errors.append("deployment.backup_policy must verify backup expiry")
        elif field == "identity_policy":
            revocation = candidate.get("revocation", {})
            reauth = candidate.get("reauthentication", {})
            if not revocation.get("revoke_on_token_or_tenant_authorization_change"):
                errors.append(
                    "deployment.identity_policy must revoke changed authorization"
                )
            if (
                not reauth.get("required_after_expiry")
                or reauth.get("must_not_replay_command") is not True
            ):
                errors.append(
                    "deployment.identity_policy must require re-authentication without replay"
                )
    return tuple(errors)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Validate release manifests")
    parser.add_argument(
        "--require-ready",
        action="store_true",
        help="fail unless the production candidate is ready for release",
    )
    args = parser.parse_args(argv)
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    errors = list(validate(manifest))
    production = json.loads(PRODUCTION_MANIFEST_PATH.read_text(encoding="utf-8"))
    errors.extend(
        f"production: {error}"
        for error in validate(
            production,
            api_version="scamguard.production/v1",
            scope="production-candidate",
        )
    )
    errors.extend(
        f"production: {error}"
        for error in validate_production_artifacts(
            production, require_ready=args.require_ready
        )
    )
    if args.require_ready and production.get("release", {}).get("status") != "ready":
        errors.append("production: release.status must be ready for release")
    if errors:
        print("FAIL release manifest")
        for error in errors:
            print(f"- {error}")
        return 1
    print(
        "PASS release manifests "
        f"({MANIFEST_PATH.relative_to(ROOT)}, "
        f"{PRODUCTION_MANIFEST_PATH.relative_to(ROOT)})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
