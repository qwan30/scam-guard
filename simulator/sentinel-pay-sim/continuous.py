"""Generate continuous synthetic development history. No final cohort is created."""

import argparse
from pathlib import Path
import random
from tempfile import TemporaryDirectory
from uuid import UUID

from generate import DAY, digest, emit, stamp

PROFILES = {"small": (20000, 1000), "scale": (1000000, 50000)}


def generate(root, seed, profile):
    size, count = PROFILES[profile]
    rng = random.Random(f"continuous/{profile}/{seed}")
    ids = random.Random(f"continuous/ids/{profile}/{seed}")
    truth = random.Random(f"continuous/outcomes/{profile}/{seed}")

    def uid():
        return str(UUID(int=ids.getrandbits(128), version=4))

    tenant = uid()
    accounts = [uid() for _ in range(count)]
    people = count - 20
    devices = [uid() for _ in range(people // 2)]
    runtime = root / "runtime"
    runtime.mkdir(mode=0o700)
    with (
        (runtime / "accounts.jsonl").open("x", encoding="utf8", newline="\n") as users,
        (runtime / "transfers.jsonl").open(
            "x", encoding="utf8", newline="\n"
        ) as events,
        (root / "outcomes.jsonl").open("x", encoding="utf8", newline="\n") as labels,
    ):
        for account in accounts:
            emit(users, schema_version=1, tenant_id=tenant, account_id=account)
        for i in range(size):
            at = i * 162 * DAY // size
            day = at // DAY
            active = people * (8 + (day >= 84) + (day >= 123)) // 10
            sender = rng.randrange(active)
            recipient = rng.randrange(active - 1)
            recipient += recipient >= sender
            if rng.random() < 0.2:
                recipient = people + sender % 20
            elif rng.random() < 0.08:
                recipient = people
            switch = rng.random() < 0.08
            device = uid() if switch else devices[sender // 2]
            delay = rng.randrange(60, DAY) if rng.random() < 0.025 else 0
            amount = 1000 * rng.randint(1, 2000)
            if rng.random() < 0.035:
                amount *= 10
            intent = uid()
            emit(
                events,
                schema_version=1,
                tenant_id=tenant,
                intent_id=intent,
                sender_id=accounts[sender],
                recipient_id=accounts[recipient],
                device_id=device,
                amount_vnd=amount,
                evidence_id=None,
                event_time=stamp(at),
                available_at=stamp(at + delay),
            )
            if day < 54:
                split = "train"
            elif 84 <= day < 93:
                split = "validation"
            elif 123 <= day < 132:
                split = "calibration"
            else:
                continue
            probability = 0.015 + 0.035 * switch + 0.025 * (amount > 2000000)
            label = "positive" if truth.random() < probability else "negative"
            state = truth.random()
            if state < 0.04:
                label = "unknown"
            elif state < 0.045:
                label = "revoked"
            maturity = stamp(at + 30 * DAY)
            emit(
                labels,
                intent_id=intent,
                split=split,
                label=label,
                known_at=None if label == "unknown" else maturity,
                maturity_at=maturity,
            )
    counts = {"accounts.jsonl": count, "transfers.jsonl": size}
    with (runtime / "manifest.json").open("x", encoding="utf8", newline="\n") as public:
        emit(
            public,
            schema_version=1,
            tenant_id=tenant,
            counts=counts,
            sha256={name: digest(runtime / name) for name in counts},
        )
    with (root / "manifest.json").open("x", encoding="utf8", newline="\n") as private:
        emit(
            private,
            profile="continuous-v1",
            size=profile,
            seed=seed,
            generator=digest(Path(__file__)),
            base=digest(Path(__file__).with_name("generate.py")),
            cutoff=stamp(162 * DAY),
            runtime_sha256=digest(runtime / "manifest.json"),
            outcomes_sha256=digest(root / "outcomes.jsonl"),
        )


def build(output, seed, profile):
    if any(p.is_symlink() or p.is_junction() for p in output.parents):
        raise ValueError("linked parent")
    if output.exists() or output.is_symlink() or output.is_junction():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as folder:
        root = Path(folder) / "development"
        root.mkdir(mode=0o700)
        generate(root, seed, profile)
        root.rename(output)
    return digest(output / "manifest.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--profile", choices=PROFILES, required=True)
    print(build(**vars(parser.parse_args())))
