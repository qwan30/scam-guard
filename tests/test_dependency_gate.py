from datetime import date

from scripts.dependency_gate import (
    ROOT,
    build_scan_command,
    findings_from_report,
    validate_policy,
)


def test_scan_command_covers_the_repository_source_tree(tmp_path):
    command = build_scan_command("osv-scanner", tmp_path / "report.json")
    assert command[:4] == ["osv-scanner", "scan", "source", str(ROOT)]
    assert "--recursive" in command
    assert "-L" not in command


def test_findings_are_deduplicated_with_manifest_locations():
    report = {
        "results": [
            {
                "source": {"path": "pipeline/risk/requirements.txt"},
                "packages": [
                    {
                        "package": {"name": "lightgbm", "version": "4.7.0"},
                        "vulnerabilities": [
                            {"id": "GHSA-test", "aliases": ["CVE-test"]}
                        ],
                    }
                ],
            },
            {
                "source": {"path": "pipeline/risk/requirements.txt"},
                "packages": [
                    {
                        "package": {"name": "lightgbm", "version": "4.7.0"},
                        "vulnerabilities": [
                            {"id": "GHSA-test", "aliases": ["CVE-test"]}
                        ],
                    }
                ],
            },
        ]
    }
    findings = findings_from_report(report)
    assert len(findings) == 1
    assert len(findings[0]["packages"]) == 2


def test_blocked_or_unknown_findings_fail_release():
    finding = [{"id": "GHSA-test"}]
    assert validate_policy(finding, {"entries": []}, date(2026, 12, 29))
    assert validate_policy(
        finding,
        {"entries": [{"id": "GHSA-test", "status": "blocked"}]},
        date(2026, 12, 29),
    )


def test_accepted_exception_requires_current_owner_and_recheck():
    finding = [{"id": "GHSA-test"}]
    policy = {
        "entries": [
            {
                "id": "GHSA-test",
                "status": "accepted",
                "owner": "security-platform",
                "expires": "2027-01-31",
                "recheck_after": "2027-01-15",
                "last_scan": "2026-12-29",
                "mitigation": "isolated runtime",
            }
        ]
    }
    assert not validate_policy(finding, policy, date(2026, 12, 29))
    assert validate_policy(finding, policy, date(2027, 2, 1))


def test_accepted_exception_requires_a_recorded_rescan():
    finding = [{"id": "GHSA-test"}]
    policy = {
        "entries": [
            {
                "id": "GHSA-test",
                "status": "accepted",
                "owner": "security-platform",
                "expires": "2027-01-31",
                "recheck_after": "2027-01-15",
                "mitigation": "isolated runtime",
            }
        ]
    }
    assert any("last_scan" in error for error in validate_policy(finding, policy))


def test_accepted_exception_recheck_cannot_predate_last_scan():
    finding = [{"id": "GHSA-test"}]
    policy = {
        "entries": [
            {
                "id": "GHSA-test",
                "status": "accepted",
                "owner": "security-platform",
                "expires": "2027-01-31",
                "recheck_after": "2026-12-01",
                "last_scan": "2026-12-29",
                "mitigation": "isolated runtime",
            }
        ]
    }
    assert any(
        "recheck is earlier than its last scan" in error
        for error in validate_policy(finding, policy, date(2026, 12, 29))
    )
