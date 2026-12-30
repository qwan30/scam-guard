"""Fail-closed dependency release gate for the complete repository source tree."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFESTS = (
    "requirements.txt",
    "pipeline/batch/requirements.txt",
    "pipeline/evidence/requirements.txt",
    "pipeline/features/requirements.txt",
    "pipeline/risk/requirements.txt",
    "pipeline/stream/requirements.txt",
    "services/protect/requirements-test.txt",
    "simulator/sentinel-pay-sim/requirements.txt",
    "services/core/pom.xml",
    "tests/db/pom.xml",
    "tests/decision/pom.xml",
    "tests/decision/package-lock.json",
)


def build_scan_command(scanner, output_path):
    """Build a recursive source scan so new manifests cannot bypass the gate."""
    return [
        scanner,
        "scan",
        "source",
        str(ROOT),
        "--recursive",
        "--format",
        "json",
        "--output-file",
        str(output_path),
    ]


def findings_from_report(report):
    findings = {}
    for result in report.get("results", []):
        source = result.get("source", {}).get("path", "")
        for package in result.get("packages", []):
            item = package.get("package", {})
            for vulnerability in package.get("vulnerabilities", []):
                identifier = vulnerability.get("id")
                if not identifier:
                    continue
                record = findings.setdefault(
                    identifier,
                    {
                        "id": identifier,
                        "aliases": vulnerability.get("aliases", []),
                        "packages": [],
                    },
                )
                record["packages"].append(
                    {
                        "name": item.get("name"),
                        "version": item.get("version"),
                        "source": source,
                    }
                )
    return tuple(findings.values())


def validate_policy(findings, policy, today=None):
    today = today or dt.date.today()
    entries = {entry.get("id"): entry for entry in policy.get("entries", [])}
    errors = []
    for finding in findings:
        entry = entries.get(finding["id"])
        if entry is None:
            errors.append(f"{finding['id']} has no dependency policy entry")
            continue
        if entry.get("status") != "accepted":
            errors.append(
                f"{finding['id']} is {entry.get('status', 'unclassified')}, release owner approval is required"
            )
            continue
        missing = [
            field
            for field in (
                "owner",
                "expires",
                "mitigation",
                "recheck_after",
                "last_scan",
            )
            if not entry.get(field)
        ]
        if missing:
            errors.append(f"{finding['id']} is missing {', '.join(missing)}")
            continue
        try:
            expires = dt.date.fromisoformat(entry["expires"])
            recheck_after = dt.date.fromisoformat(entry["recheck_after"])
            last_scan = dt.date.fromisoformat(entry["last_scan"])
        except ValueError:
            errors.append(f"{finding['id']} has an invalid policy date")
            continue
        if last_scan > today:
            errors.append(f"{finding['id']} last scan is in the future")
        if recheck_after < last_scan:
            errors.append(
                f"{finding['id']} recheck is earlier than its last scan"
            )
        if expires < today:
            errors.append(f"{finding['id']} exception expired on {expires.isoformat()}")
        if recheck_after > expires:
            errors.append(f"{finding['id']} recheck is later than its expiry")
    return tuple(errors)


def scan(scanner, policy_path):
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    for manifest in MANIFESTS:
        path = ROOT / manifest
        if not path.is_file():
            raise FileNotFoundError(path)
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as output:
        report_path = Path(output.name)
    try:
        command = build_scan_command(scanner, report_path)
        completed = subprocess.run(command, cwd=ROOT, check=False)
        report = json.loads(report_path.read_text(encoding="utf-8"))
    finally:
        report_path.unlink(missing_ok=True)
    findings = findings_from_report(report)
    errors = list(validate_policy(findings, policy))
    if completed.returncode and not findings:
        errors.append(f"osv-scanner exited with status {completed.returncode}")
    if errors:
        print("FAIL dependency gate")
        for error in errors:
            print(f"- {error}")
        return 1
    print(
        "PASS dependency gate recursive source scan; "
        f"{len(MANIFESTS)} required manifests present"
    )
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--scanner", default=shutil.which("osv-scanner") or "osv-scanner"
    )
    parser.add_argument(
        "--policy", type=Path, default=ROOT / "docs" / "dependency-policy.json"
    )
    args = parser.parse_args(argv)
    return scan(args.scanner, args.policy)


if __name__ == "__main__":
    sys.exit(main())
