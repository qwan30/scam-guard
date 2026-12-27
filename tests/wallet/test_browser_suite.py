import json
import shutil
import subprocess
from pathlib import Path
from zipfile import ZipFile

import pytest

import browser_suite as suite


@pytest.fixture
def run(monkeypatch, tmp_path):
    monkeypatch.setattr(suite, "REPORT", tmp_path / "ledger.json")
    monkeypatch.setattr(suite, "source", lambda: {"commit": "candidate"})
    monkeypatch.setattr(suite, "migrations", lambda: 54)
    monkeypatch.setattr(suite, "images", lambda: {"decoder": "v1"})
    monkeypatch.setattr(suite, "jar_hash", lambda: "core")
    calls = []

    def launch(args, **kwargs):
        calls.append(args[-1])
        if args[-1] == "wallet-build":
            return subprocess.CompletedProcess(args, 0)
        name = Path(args[-1]).stem.removeprefix("run_")
        stdout = "".join("PASS " + k + " private\n" for k in suite.SUITES[name])
        return subprocess.CompletedProcess(args, 0, stdout.encode(), b"private")

    monkeypatch.setattr(subprocess, "run", launch)
    return calls


def ledger():
    raw = suite.REPORT.read_text(encoding="utf8")
    assert "private" not in raw
    return json.loads(raw)


def test_full_suite(run):
    assert suite.main("make") == 0
    assert run == ["wallet-build"] + [f"tests/wallet/run_{s}.py" for s in suite.SUITES]
    assert ledger()["status"] == "PASS"
    assert len(ledger()["suites"]) == 11


@pytest.mark.parametrize("failure", ["incomplete", "exit", "unavailable"])
def test_partial_is_failure(monkeypatch, run, failure):
    original = subprocess.run

    def launch(args, **kwargs):
        result = original(args, **kwargs)
        if args[-1].endswith("/run_protect.py"):
            if failure == "unavailable":
                raise OSError("private")
            if failure == "incomplete":
                result.stdout = result.stdout.splitlines()[0]
            else:
                result.returncode = 1
        return result

    monkeypatch.setattr(subprocess, "run", launch)
    assert suite.main("make") == 1
    assert ledger()["status"] == "FAIL"
    assert ledger()["suites"]["protect"]["status"] == "FAIL"
    assert ledger()["suites"]["demo_checks"]["status"] == "PASS"


@pytest.mark.parametrize("field", ["source", "jar_hash", "images"])
def test_drift(monkeypatch, run, field):
    assert suite.main("make") == 0
    original = getattr(suite, field)
    values = iter([original()])
    monkeypatch.setattr(suite, field, lambda: next(values, "changed"))
    if field == "images":
        assert suite.main("make") == 1
        assert ledger()["status"] == "FAIL"
    else:
        with pytest.raises(ValueError):
            suite.main("make")
        assert ledger()["status"] == "INCOMPLETE"


def test_stale_jar(monkeypatch, tmp_path):
    jar = tmp_path / "core.jar"
    monkeypatch.setattr(suite, "JAR", jar)
    with ZipFile(jar, "w") as output:
        output.writestr("BOOT-INF/classes/db/migration/stale.sql", b"")
    with pytest.raises(ValueError, match="migration mismatch"):
        suite.migrations()


def test_dry_run_does_not_launch_python():
    make = shutil.which("make") or shutil.which("mingw32-make")
    assert make
    dry = subprocess.check_output([make, "-n", "test-e2e", "PYTHON=echo"], text=True)
    assert dry.count("browser_suite.py") == 1


def test_source_restored_before_end(monkeypatch, run):
    def snapshot():
        return {"commit": "changed" if len(run) == 2 else "candidate"}

    monkeypatch.setattr(suite, "source", snapshot)
    with pytest.raises(ValueError, match="Candidate changed"):
        suite.main("make")
    assert len(run) == 2
    assert ledger()["status"] == "INCOMPLETE"


def test_linked_destination_is_replaced(run, tmp_path):
    other = tmp_path / "other"
    other.write_bytes(b"unrelated")
    suite.REPORT.hardlink_to(other)
    assert suite.main("make") == 0
    assert other.read_bytes() == b"unrelated"
