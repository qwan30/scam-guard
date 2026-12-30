import json

import yaml

from scripts.release_manifest import (
    MANIFEST_PATH,
    PRODUCTION_MANIFEST_PATH,
    validate,
    validate_production_artifacts,
    main,
)


def test_checked_in_release_manifest_is_structurally_complete():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert validate(manifest) == ()
    assert manifest["operations"]["docker_integration"]["status"] == "blocked"


def test_manifest_requires_owner_and_rescan_fields():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["dependency_gate"]["required_exception_fields"].remove("owner")
    assert any("owner" in error for error in validate(manifest))


def test_manifest_rejects_missing_evidence():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["operations"]["rollback"]["evidence"] = ["docs/runbooks/missing.md"]
    assert any("evidence does not exist" in error for error in validate(manifest))


def test_manifest_requires_docker_integration_operation():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    del manifest["operations"]["docker_integration"]
    assert "operations.docker_integration is required" in validate(manifest)


def test_manifest_requires_all_production_operations():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    del manifest["operations"]["telemetry"]
    assert "operations.telemetry is required" in validate(manifest)


def test_manifest_requires_recursive_dependency_scan():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["dependency_gate"]["scan_scope"] = "single lockfiles"
    assert any(
        "recursive repository source scan" in error for error in validate(manifest)
    )


def test_manifest_requires_dependency_gate_runbook():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["dependency_gate"]["runbook"] = "docs/runbooks/missing.md"
    assert any(
        "dependency_gate.runbook does not exist" in error
        for error in validate(manifest)
    )


def test_manifest_rejects_unbound_source_commit():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["release"]["source_commit"] = "latest"
    assert any("source_commit must be" in error for error in validate(manifest))


def test_manifest_rejects_evidence_outside_repository():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["operations"]["rollback"]["evidence"] = [str(MANIFEST_PATH.resolve())]
    assert any("evidence does not exist" in error for error in validate(manifest))


def test_manifest_rejects_traversal_evidence_path():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["operations"]["rollback"]["evidence"] = ["..\\outside.md"]
    assert any("evidence does not exist" in error for error in validate(manifest))


def test_production_candidate_manifest_is_structurally_complete():
    manifest = json.loads(PRODUCTION_MANIFEST_PATH.read_text(encoding="utf-8"))
    assert (
        validate(
            manifest,
            api_version="scamguard.production/v1",
            scope="production-candidate",
        )
        == ()
    )
    deployment = manifest["deployment"]
    assert manifest["operations"]["docker_integration"]["status"] == "blocked"
    assert all(
        deployment.get(field)
        for field in (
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
    )


def test_require_ready_rejects_blocked_candidate(capsys):
    assert main(["--require-ready"]) == 1
    assert "release.status must be ready for release" in capsys.readouterr().out


def test_require_ready_rejects_blocked_policy_artifacts():
    manifest = json.loads(PRODUCTION_MANIFEST_PATH.read_text(encoding="utf-8"))
    errors = validate_production_artifacts(manifest, require_ready=True)
    assert "deployment.observability must be ready for release" in errors
    assert "deployment.backup_policy must be ready for release" in errors
    assert "deployment.identity_policy must be ready for release" in errors


def test_ready_production_manifest_rejects_unbound_placeholders():
    manifest = json.loads(PRODUCTION_MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["release"]["status"] = "ready"
    errors = validate(
        manifest,
        api_version="scamguard.production/v1",
        scope="production-candidate",
    )
    assert "release.source_commit must be bound before ready" in errors
    assert "ready manifest cannot contain filled-by placeholders" in errors


def test_ready_production_manifest_requires_passing_operations():
    manifest = json.loads(PRODUCTION_MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["release"]["status"] = "ready"
    manifest["release"]["source_commit"] = "a" * 40
    errors = validate(
        manifest,
        api_version="scamguard.production/v1",
        scope="production-candidate",
    )
    assert "ready manifest requires every operation to have status pass" in errors


def test_observability_candidate_has_owned_alerts_and_runbooks():
    manifest = yaml.safe_load(
        (PRODUCTION_MANIFEST_PATH.parent / "observability.yaml").read_text(
            encoding="utf-8"
        )
    )
    assert manifest["status"] == "blocked"
    assert manifest["scrape"]["timeout"] == "5s"
    assert len(manifest["alerts"]) >= 5
    for alert in manifest["alerts"]:
        assert alert["owner"]
        assert alert["expression"]
        assert alert["runbook"]
        assert alert["notification_destination"]


def test_production_manifest_rejects_missing_observability_candidate():
    manifest = json.loads(PRODUCTION_MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["deployment"]["observability"] = "deploy/production/missing.yaml"
    errors = validate(
        manifest,
        api_version="scamguard.production/v1",
        scope="production-candidate",
    )
    assert "deployment.observability does not exist" in errors


def test_production_manifest_rejects_missing_backup_policy():
    manifest = json.loads(PRODUCTION_MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["deployment"]["backup_policy"] = "deploy/production/missing.yaml"
    errors = validate(
        manifest,
        api_version="scamguard.production/v1",
        scope="production-candidate",
    )
    assert "deployment.backup_policy does not exist" in errors


def test_production_manifest_rejects_missing_identity_policy():
    manifest = json.loads(PRODUCTION_MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["deployment"]["identity_policy"] = "deploy/production/missing.yaml"
    errors = validate(
        manifest,
        api_version="scamguard.production/v1",
        scope="production-candidate",
    )
    assert "deployment.identity_policy does not exist" in errors


def test_production_artifacts_reject_malformed_alert_rule():
    manifest = json.loads(PRODUCTION_MANIFEST_PATH.read_text(encoding="utf-8"))
    policy_path = PRODUCTION_MANIFEST_PATH.parent / "observability.yaml"
    policy = yaml.safe_load(policy_path.read_text(encoding="utf-8"))
    policy["alerts"][0].pop("owner")
    original = policy_path.read_text(encoding="utf-8")
    try:
        policy_path.write_text(
            yaml.safe_dump(policy, sort_keys=False), encoding="utf-8"
        )
        assert any(
            "alerts require owner" in error
            for error in validate_production_artifacts(manifest)
        )
    finally:
        policy_path.write_text(original, encoding="utf-8")


def test_production_artifacts_reject_missing_alert_runbook():
    manifest = json.loads(PRODUCTION_MANIFEST_PATH.read_text(encoding="utf-8"))
    policy_path = PRODUCTION_MANIFEST_PATH.parent / "observability.yaml"
    policy = yaml.safe_load(policy_path.read_text(encoding="utf-8"))
    policy["alerts"][0]["runbook"] = "docs/runbooks/missing.md"
    original = policy_path.read_text(encoding="utf-8")
    try:
        policy_path.write_text(yaml.safe_dump(policy, sort_keys=False), encoding="utf-8")
        assert any(
            "alert runbook does not exist" in error
            for error in validate_production_artifacts(manifest)
        )
    finally:
        policy_path.write_text(original, encoding="utf-8")


def test_backup_policy_candidate_preserves_rpo_rto_and_expiry_checks():
    policy = yaml.safe_load(
        (PRODUCTION_MANIFEST_PATH.parent / "backup-policy.yaml").read_text(
            encoding="utf-8"
        )
    )
    assert policy["status"] == "blocked"
    assert policy["targets"] == {"rpo_minutes": 15, "rto_minutes": 30}
    assert "backup expiry" in policy["verification"]["required_checks"]
    assert policy["verification"]["schedule"] == "weekly"


def test_identity_policy_candidate_requires_reauth_without_replay():
    policy = yaml.safe_load(
        (PRODUCTION_MANIFEST_PATH.parent / "identity-policy.yaml").read_text(
            encoding="utf-8"
        )
    )
    assert policy["status"] == "blocked"
    assert policy["revocation"]["revoke_on_token_or_tenant_authorization_change"]
    assert policy["reauthentication"]["required_after_expiry"]
    assert policy["reauthentication"]["must_not_replay_command"]


def test_manifest_rejects_artifact_outside_repository():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["components"]["protect"]["artifact"] = "..\\outside.jar"
    assert any(
        "components.protect.artifact is required" in error
        for error in validate(manifest)
    )
