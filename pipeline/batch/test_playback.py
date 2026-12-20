import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys

import pytest

from pipeline.batch.playback import playback
from pipeline.batch.publish import Rejected, digest
from pipeline.batch.test_publish import setup_batch


class VirtualClock:
    now = 0

    def sleep(self, seconds):
        self.now += max(1, round(seconds * 1e9))


def test_pacing_and_integrity(tmp_path):
    grant = setup_batch(tmp_path)
    sink = io.BytesIO()
    clock = VirtualClock()
    for rate in (0, -1, True, 1.2, 1000001):
        with pytest.raises(Rejected):
            playback(tmp_path, grant.manifest_sha256, rate, sink)
    with pytest.raises(Rejected):
        playback(tmp_path, "0" * 64, 1, sink)
    assert not sink.getvalue()
    report = playback(
        tmp_path,
        grant.manifest_sha256,
        2,
        sink,
        clock=lambda: clock.now,
        sleep=clock.sleep,
    )
    assert report["elapsed_ns"] == 500000000
    assert report["events"] == 2
    assert sink.getvalue() == (tmp_path / "transfers.jsonl").read_bytes()
    (tmp_path / "transfers.jsonl").write_bytes(b"bad")
    sink = io.BytesIO()
    with pytest.raises(Rejected):
        playback(tmp_path, grant.manifest_sha256, 1, sink)
    assert not sink.getvalue()


def test_dev_speed(tmp_path):
    runs = []
    generator = (
        Path(__file__).resolve().parents[2] / "simulator/sentinel-pay-sim/generate.py"
    )
    for rate in (5000, 20000):
        dest = tmp_path / str(rate)
        subprocess.run(
            [sys.executable, str(generator), "--seed", "42", "--output", str(dest)],
            check=True,
        )
        runtime = dest / "runtime"
        pin = digest(runtime / "manifest.json")
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pipeline.batch.playback",
                str(runtime),
                "--rate",
                str(rate),
                "--manifest-sha256",
                pin,
            ],
            check=True,
            capture_output=True,
        )
        report = json.loads(result.stderr)
        assert report["elapsed_ns"] >= (20000 - 1) * 1000000000 // rate
        assert report["sha256"] == hashlib.sha256(result.stdout).hexdigest()
        expected = sorted(
            (runtime / "transfers.jsonl").read_bytes().splitlines(keepends=True),
            key=lambda line: json.loads(line)["available_at"],
        )
        assert report["events"] == len(expected) == 20000
        assert b"".join(expected) == result.stdout
        oracle = digest(dest / "offline/oracle.jsonl")
        print(report, "runtime", pin, "oracle", oracle)
        runs.append((pin, report["sha256"], oracle))
    assert runs[0] == runs[1]
