"""Build the pinned, synthetic development bundle without publishing final labels."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from pipeline.risk.development import train

DEVELOPMENT_PIN = "e8fb8c56eb900fa5ac156dec648e828dd504bc11f3d9a96d55c0737ff6d227f8"


def require_directory(path, names):
    if (
        path.is_symlink()
        or path.is_junction()
        or not path.is_dir()
        or {item.name for item in path.iterdir()} != set(names)
    ):
        raise ValueError("bundle conflict")


def verify_files(folder, expected):
    require_directory(folder, expected)
    for name, digest in expected.items():
        item = folder / name
        if item.is_symlink() or item.is_junction() or not item.is_file():
            raise ValueError("bundle conflict")
        with item.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("bundle conflict")


def verify_bundle(folder, inputs, models):
    require_directory(folder, {"development", "candidates"})
    verify_files(folder / "development", inputs)
    verify_files(folder / "candidates", models)


def build(root):
    if any(path.is_symlink() or path.is_junction() for path in (root, *root.parents)):
        raise ValueError("bundle conflict")
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root) as staging:
        bundle = Path(staging) / "bundle"
        bundle.mkdir()
        dev = bundle / "development"
        with TemporaryDirectory(dir=staging) as private:
            world = Path(private) / "world"
            subprocess.run(
                [
                    sys.executable,
                    "-X",
                    "utf8",
                    "simulator/sentinel-pay-sim/generate.py",
                    "--output",
                    str(world),
                    "--seed",
                    "42",
                    "--maturity-gaps",
                ],
                check=True,
            )
            source = world / "development"
            require_directory(
                source, {"manifest.json", "attempts.jsonl", "outcomes.jsonl"}
            )
            dev.mkdir()
            for item in source.iterdir():
                if item.is_symlink() or item.is_junction() or not item.is_file():
                    raise ValueError("bundle conflict")
                item.rename(dev / item.name)
        manifest = dev / "manifest.json"
        raw = manifest.read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(raw).hexdigest() != DEVELOPMENT_PIN:
            raise ValueError("unexpected development export")
        manifest.write_bytes(raw)
        inputs = json.loads(raw)["sha256"] | {"manifest.json": DEVELOPMENT_PIN}
        verify_files(dev, inputs)
        report = train(dev, DEVELOPMENT_PIN, bundle / "candidates", 137)
        if (
            set(report["sha256"]) != {"B0", "B1", "B2"}
            or report["source_sha256"] != DEVELOPMENT_PIN
        ):
            raise ValueError("bundle conflict")
        pin = hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest()
        models = {name + ".json": digest for name, digest in report["sha256"].items()}
        models["manifest.json"] = pin
        verify_bundle(bundle, inputs, models)
        destination = root / pin
        if (
            destination.exists()
            or destination.is_symlink()
            or destination.is_junction()
        ):
            verify_bundle(destination, inputs, models)
        else:
            bundle.rename(destination)
        return pin


if __name__ == "__main__":
    root = Path("build/risk-baseline")
    pin = build(root)
    print(json.dumps({"bundle": (root / pin).as_posix(), "manifest_sha256": pin}))
