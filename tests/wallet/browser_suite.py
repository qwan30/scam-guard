"""Run the Protect browser journeys serially against one freshly built wallet."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

CORE = Path("services/core")
JAR = CORE / "target/wallet-1.0.0.jar"
REPORT = Path("build/test-e2e.json")
SUITES = {
    "protect": (
        "loopback session",
        "delayed inbox",
        "ALLOW lost",
        "WARN, DEGRADED",
        "K4 browser",
        "HELD, DENIED",
        "HELD DENY ",
        "HELD RELEASE ",
        "in-app notification",
    ),
    "protect_funds": ("RC-T13 loss=core ", "RC-T13 loss=browser ", "RC-T13 loss=None "),
    "protect_payee": ("owner-only grant recovery", "320px Chrome explicit payee"),
    "protect_restart": ("Chrome gateway restarts",),
    "protect_incident": ("incident submission", "incident timeline"),
    "protect_appeal": ("denied appeal", "same outcome receipt", "incident appeal"),
    "protect_report": ("Chrome pre-payment report", "Chrome transaction report"),
    "protect_request": (
        "cancellation fences",
        "Chrome owner inbox",
        "Chrome withdrawal hides",
    ),
    "protect_checks": (
        "Chrome explicit consent",
        "Chrome queued cancellation",
        "Chrome image-only",
        "Chrome second tab",
        "Chrome mixed input",
    ),
    "report_attachment": ("Chrome report attachment",),
    "demo_checks": (
        "demo automatic mixed",
        "Chrome selected image",
        "Chrome closed panel",
        "Chrome owner history",
        "demo withdrawal",
        "stopped demo",
    ),
}
IMAGES = ("scamguard-decoder:v1", "scamguard-decoder:fixtures")
OCR = {
    "protect_payee",
    "protect_request",
    "protect_checks",
    "report_attachment",
    "demo_checks",
}


def git(*args):
    return subprocess.check_output(["git", *args])


def source():
    digest = hashlib.sha256()
    files = git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    for name in sorted(set(files.split(b"\0")) - {b""}):
        digest.update(name + b"\0")
        digest.update(hashlib.sha256(Path(os.fsdecode(name)).read_bytes()).digest())
    return {
        "commit": git("rev-parse", "HEAD").decode().strip(),
        "dirty": bool(git("status", "--porcelain", "-uall")),
        "source_sha256": digest.hexdigest(),
    }


def jar_hash():
    return hashlib.sha256(JAR.read_bytes()).hexdigest()


def migrations():
    prefix = "BOOT-INF/classes/db/migration/"
    expected = {
        prefix + p.name: p.read_bytes()
        for p in (CORE / "src/main/resources/db/migration").glob("*.sql")
    }
    with ZipFile(JAR) as jar:
        names = [
            n for n in jar.namelist() if n.startswith(prefix) and n.endswith(".sql")
        ]
        if (
            not expected
            or sorted(names) != sorted(expected)
            or any(jar.read(n) != expected[n] for n in names)
        ):
            raise ValueError("Wallet migration mismatch")
    return len(expected)


def images():
    ids = subprocess.check_output(
        ["docker", "image", "inspect", "--format={{.Id}}", *IMAGES],
        text=True,
        stderr=subprocess.DEVNULL,
        timeout=15,
    ).splitlines()
    return dict(zip(IMAGES, ids, strict=True))


def exercise(name):
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-u", f"tests/wallet/run_{name}.py"],
        capture_output=True,
    )
    lines = result.stdout.decode("utf8", errors="replace").splitlines()
    missing = [
        key
        for key in SUITES[name]
        if not any(s.startswith("PASS " + key) for s in lines)
    ]
    return {
        "expected": len(SUITES[name]),
        "exit": result.returncode,
        "missing": missing,
        "status": "FAIL" if result.returncode or missing else "PASS",
    }


def save(report):
    REPORT.parent.mkdir(exist_ok=True)
    if REPORT.parent.resolve() != REPORT.parent.absolute():
        raise ValueError("Linked report directory")
    with TemporaryDirectory(dir=REPORT.parent) as folder:
        staged = Path(folder) / REPORT.name
        staged.write_bytes((json.dumps(report, indent=2) + "\n").encode())
        staged.replace(REPORT)


def main(make):
    results = {}
    report = {"status": "INCOMPLETE", "suites": results}
    save(report)
    if not __debug__:
        raise SystemExit("Assertions required")
    candidate = source()
    report.update(candidate)
    subprocess.run([make, "wallet-build"], check=True)
    artifact = jar_hash()
    report.update(jar_sha256=artifact, migrations=migrations())
    for name in SUITES:
        if source() != candidate or jar_hash() != artifact:
            raise ValueError("Candidate changed during run")
        print("Running", name)
        try:
            if name in OCR:
                current = images()
                if current != report.setdefault("images", current):
                    raise ValueError("Decoder changed during run")
            result = exercise(name)
            if name in OCR and images() != current:
                raise ValueError("Decoder changed during run")
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            result = {"status": "FAIL", "error": type(exc).__name__}
        results[name] = result
        save(report)
        print(name, result)
    if source() != candidate or jar_hash() != artifact:
        raise ValueError("Candidate changed during run")
    passed = all(r["status"] == "PASS" for r in results.values())
    report["status"] = "PASS" if passed else "FAIL"
    save(report)
    print(report["status"], len(results), "Protect suites", REPORT)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
