"""Compare Java and Python scores AND inclusive threshold decisions on development rows."""

import argparse
import hashlib
from itertools import product
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np

from pipeline.risk import continuous, development
from pipeline.risk.models import predict


def run(dataset, candidates, pin):
    raw = (candidates / "manifest.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == pin
    manifest = json.loads(raw)
    if manifest["profile"] == "continuous-v1":
        data, report = continuous.prepare(dataset, manifest["source_sha256"])
        assert report == {
            k: v for k, v in manifest.items() if k not in {"seed", "sha256"}
        }
    else:
        assert manifest["profile"] == "development-gaps-v1"
        data, _ = development.prepare(dataset, manifest["source_sha256"])
    x = np.concatenate([values for values, _ in data])
    lines = "".join(",".join(map(str, row)) + "\n" for row in x)
    with TemporaryDirectory() as temp:
        libs = []
        with ZipFile("services/core/target/wallet-1.0.0.jar") as jar:
            for f in jar.namelist():
                if f.startswith("BOOT-INF/lib/jackson-") and f.endswith(".jar"):
                    libs.append(jar.extract(f, temp))
        cp = os.pathsep.join([temp, *libs])
        subprocess.run(
            [
                "javac",
                "-cp",
                cp,
                "-d",
                temp,
                "services/core/src/main/java/sentinel/RiskCandidate.java",
                "tests/risk/ScoreParity.java",
            ],
            check=True,
        )
        for name in ("B0", "B1", "B2", "B0-probe"):
            if name == "B0-probe":
                x = np.array(
                    [
                        [amount, count, volume, inbound, pair, seen, *payee, cold]
                        for amount, count, volume, inbound, pair, seen, payee, cold in product(
                            [4999999, 5000000, 19999999, 20000000],
                            [4, 5],
                            [19999999, 20000000],
                            [19, 20],
                            [0, 1],
                            [0, 1],
                            np.eye(4, dtype=int),
                            [0, 1],
                        )
                    ]
                )
                lines = "".join(",".join(map(str, row)) + "\n" for row in x)
                probe = json.loads((candidates / "B0.json").read_bytes())
                probe.update(
                    slope=0.5,
                    offset=-2.0,
                    calibration="platt",
                    thresholds={"0.001": 0.9, "0.01": 0.5},
                )
                path = Path(temp) / "probe.json"
                path.write_text(json.dumps(probe), encoding="utf8")
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
            else:
                path = candidates / (name + ".json")
                digest = manifest["sha256"][name]
            raw = path.read_bytes()
            assert hashlib.sha256(raw).hexdigest() == digest
            model = json.loads(raw)
            assert model["name"] == name.removesuffix("-probe")
            assert model["seed"] == manifest["seed"]
            expected = predict(model, x)
            result = subprocess.run(
                ["java", "-cp", cp, "sentinel.ScoreParity", path, digest],
                input=lines,
                text=True,
                stdout=subprocess.PIPE,
                check=True,
            )
            actual = np.array(
                [line.split(",") for line in result.stdout.splitlines()], dtype=float
            )
            np.testing.assert_allclose(actual[:, 0], expected, atol=1e-14, rtol=0)
            for i, rate in enumerate(["0.001", "0.01"], 1):
                np.testing.assert_array_equal(
                    actual[:, i],
                    expected >= model["thresholds"][rate],
                    err_msg=f"{name} {rate}",
                )
            print(
                "PASS",
                name,
                len(x),
                "rows, scores and both operating points",
            )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("candidates", type=Path)
    parser.add_argument("pin")
    run(**vars(parser.parse_args()))
