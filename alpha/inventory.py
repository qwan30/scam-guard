"""Generate once, verify without rewriting files in CI."""

import csv
import hashlib
import subprocess
import sys
from pathlib import Path

from . import encoded, events, host, lab, machine, read, research, security

INDEX = Path("docs/contract-index.json")
MIGRATIONS = Path("services/core/src/main/resources/db/migration")
SPEC = Path("SPEC.md")


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def specs(paths):
    if list(paths) != [SPEC]:
        raise ValueError("one active root SPEC.md required")


def trace():
    with Path("docs/traceability.csv").open(encoding="utf-8-sig") as f:
        records = list(csv.DictReader(f))
    if len(records) != 275 or len({r["id"] for r in records}) != 275:
        raise ValueError("traceability coverage changed")
    sources = {"SPEC v1.3.1": SPEC, "DESIGN v2": Path("docs/DESIGN_v2.md")}
    if {r["source_version"] for r in records} != set(sources):
        raise ValueError("unrecognized source")
    for version, path in sources.items():
        lines = path.read_text(encoding="utf8").splitlines()
        for r in records:
            if r["source_version"] != version:
                continue
            line = lines[int(r["source_line"]) - 1]
            if (
                r["expected"] if version == "DESIGN v2" else r["id"].removeprefix("QA-")
            ) not in line:
                raise ValueError(f"traceability drift: {r['id']}")
    return {
        r["id"]: {
            k: r[k]
            for k in ("owner_wp", "test_id", "source_line", "source_version", "gates")
        }
        for r in records
    }


def index():
    tracked = subprocess.check_output(
        ["git", "ls-files", "-co", "--exclude-standard", "-z"]
    )
    names = [Path(v.decode()) for v in tracked.split(b"\0") if v]
    specs(p for p in names if p.name.lower() == "spec.md")
    commit = subprocess.check_output(
        ["git", "log", "-1", "--format=%H", "--", "SPEC.md"], text=True
    ).strip()
    if not commit or hashlib.sha256(
        subprocess.check_output(["git", "show", commit + ":SPEC.md"])
    ).hexdigest() != digest(SPEC):
        raise ValueError("commit SPEC.md before generating index")
    groups = [
        ("contracts/openapi", "A3", "WP02/10/14", "RC-T03/07/17"),
        ("contracts/model-schemas", "12.2a", "WP02/05", "RC-T01"),
        ("contracts/events", "A2.3–4", "WP02/03/12", "RC-T08"),
        ("contracts/state-machines", "A1.5a", "WP02/04/08/09/11/12", "RC-T05"),
        ("contracts/privacy", "A7.2b", "WP03/04/09/14", "RC-T06"),
        ("contracts/fixtures", "18.1", "WP01/14", "A0–A6"),
        ("contracts/benchmark", "16.6", "WP13/14", "A5"),
        ("docs/runbooks", "17", "WP14", "A5"),
        (MIGRATIONS.as_posix(), "A2.1", "WP02/03/04/08/12", "RC-T01/04/05/06/09"),
    ]
    artifacts = {}
    for folder, section, owner, test in groups:
        files = sorted(p for p in Path(folder).rglob("*") if p.is_file())
        if not files:
            raise ValueError("missing " + folder)
        for p in files:
            artifacts[p.as_posix()] = dict(
                section=section,
                owner=owner,
                test=test,
                gate="A",
                sha256=digest(p),
                version=p.name.split("__")[0] if p.suffix == ".sql" else "1",
            )
    return dict(
        source_commit=commit,
        spec_sha256=digest(SPEC),
        edition="1.3.1+WP01.review1",
        requirements=trace(),
        artifacts=artifacts,
    )


def outputs():
    return (
        machine.outputs()
        | security.outputs()
        | lab.outputs()
        | events.outputs()
        | host.outputs()
        | research.outputs()
    )


def check(actual=None):
    for name, body in outputs().items():
        if Path(name).read_bytes() != body.encode():
            raise ValueError("generated artifact drift: " + name)
    if (actual if actual is not None else read(INDEX)) != index():
        raise ValueError("contract-index.json drift")


if __name__ == "__main__":
    if sys.argv[1:] == ["--write"]:
        for name, body in outputs().items():
            p = Path(name)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(body.encode())
        INDEX.write_bytes(encoded(index()).encode())
    check()
    print("PASS canonical source, traceability and contract index")
