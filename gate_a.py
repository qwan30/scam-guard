"""Execute the mandatory Contract Alpha checks from the repository root."""

import os
from pathlib import Path
import subprocess
import sys
import shutil


def run(*args, **opts):
    print("+", *args, flush=True)
    subprocess.run(args, check=True, **opts)


def main():
    if not __debug__ or os.getenv("PYTHONOPTIMIZE"):
        raise SystemExit("Assertions must be enabled")
    os.chdir(Path(__file__).resolve().parent)
    py = (sys.executable, "-X", "utf8")
    run("git", "rev-parse", "HEAD")
    run(*py, "-m", "ruff", "check", "alpha", "tests", "gate_a.py")
    run(*py, "-m", "ruff", "format", "--check", "alpha", "tests", "gate_a.py")
    run(*py, "tests/api/run.py")
    run(*py, "tests/decision/run.py")
    run(*py, "-m", "pytest", "-q", "tests/contract")
    run(*py, "tests/db/run.py")
    run(shutil.which("gitleaks") or "gitleaks", "git", "--redact", "--no-banner")
    run(
        shutil.which("osv-scanner") or "osv-scanner",
        "scan",
        "source",
        "-L",
        "requirements.txt",
        "-L",
        "tests/decision/package-lock.json",
        "-L",
        "tests/decision/pom.xml",
        "-L",
        "tests/db/pom.xml",
    )
    if subprocess.check_output(["git", "status", "--porcelain"]):
        raise SystemExit("Gate A requires a clean committed checkout")
    print("PASS Gate A automated checks")


if __name__ == "__main__":
    main()
