import argparse
import hashlib
import json
import random
import tempfile
import uuid
from contextlib import ExitStack
from datetime import datetime, timedelta
from pathlib import Path

START = datetime(2025, 1, 1)
DAY = 86400
PROFILES = {
    "dev": (20000, 1000),
    "development-1m": (1000000, 50000),
    "benchmark": (1000000, 50000),
    "stress": (5000000, 50000),
}
SPLITS = ("train", "validation", "calibration", "final")
TEXT = (
    ("Biên nhận học phí", "Dấu hiệu giả danh nhân viên", "Thiếu thông tin hóa đơn"),
    ("Đã nhận tiền thuê nhà", "Có yêu cầu giữ bí mật", "Chưa rõ danh tính bên nhận"),
    ("Đối soát đơn hàng", "Áp lực thời gian bất thường", "Chưa xác định mục đích"),
    ("Hoàn trả chi phí chung", "Cảnh báo mạo danh người thân", "Nội dung bị cắt"),
)
ACTIONS = {
    "shared_device": ["evaluate"],
    "invoice_dispute": ["open_dispute"],
    "cancel_warning": ["warn", "cancel"],
    "retraction": ["report", "retract", "reevaluate"],
    "release": ["hold", "approve", "reevaluate", "confirm"],
    "late": ["delay_delivery"],
    "duplicate": ["confirm", "confirm"],
    "stale": ["edit_amount", "confirm_old_decision"],
    "malformed": ["submit_invalid_image"],
    "outage": ["disable_model", "evaluate"],
    "repeat": ["confirm"],
    "new": ["first_transfer"],
    "expense": ["large_payment"],
    "impersonation": ["submit_evidence"],
    "report": ["report", "evaluate"],
    "tag": ["verify_tag", "evaluate"],
    "pending": ["delay_processing", "evaluate"],
    "cold": ["omit_embedding", "evaluate"],
    "cluster": ["inspect_network"],
    "session": ["change_device"],
    "hub": ["paginate_neighbors"],
    "alerts": ["raise_alert", "repeat_alert"],
    "correction": ["group", "correct_group"],
}


def stamp(seconds):
    return (START + timedelta(seconds=seconds)).isoformat() + "Z"


def digest(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def emit(file, **record):
    file.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")


def render(folder, font_path):
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.truetype(str(font_path), 22)
    with (folder / "items.jsonl").open(encoding="utf8") as src:
        count = sum(1 for _ in src)
        src.seek(0)
        selected = set(random.Random(0).sample(range(count), min(count, 2200)))
        for index, line in enumerate(src):
            if index not in selected:
                continue
            item = json.loads(line)
            image = Image.new("RGB", (620, 170), "#edf3fb")
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle((14, 14, 605, 154), 18, fill="white")
            draw.text((32, 32), "SANDBOX  /  example.invalid", "#426188", font)
            draw.multiline_text((32, 74), item["text"], "#142541", font, spacing=8)
            image.save(folder / (item["evidence_id"] + ".png"))


def generate(root, args):
    runtime, offline, evidence = (root / d for d in ("runtime", "offline", "evidence"))
    for folder in (runtime, offline, evidence):
        folder.mkdir(mode=0o700)
    size, count = PROFILES[args.profile]
    count = count if args.accounts is None else args.accounts
    actors = count - args.merchants
    households = actors // 2 if args.households is None else args.households
    if not 100 <= actors or not 1 <= households <= actors:
        raise ValueError("Require >=100 people and 1..people households")
    rng = random.Random(args.seed)
    labels = random.Random(f"truth/{args.seed}")
    ids = random.Random(f"identifiers/{args.seed}")

    def uid():
        return str(uuid.UUID(int=ids.getrandbits(128), version=4))

    tenant = uid()
    accounts = [uid() for _ in range(count)]
    devices = [uid() for _ in range(households)]
    with ExitStack() as stack:

        def stream(folder, name):
            return stack.enter_context(
                (folder / name).open("x", encoding="utf8", newline="\n")
            )

        account_file = stream(runtime, "accounts.jsonl")
        transfers = stream(runtime, "transfers.jsonl")
        oracle = stream(offline, "oracle.jsonl")
        scenarios = stream(offline, "scenarios.jsonl")
        items = stream(evidence, "items.jsonl")
        for account in accounts:
            emit(account_file, schema_version=1, tenant_id=tenant, account_id=account)
        if args.maturity_gaps:
            development = root / "development"
            development.mkdir(mode=0o700)
            attempts = stream(development, "attempts.jsonl")
            outcomes = stream(development, "outcomes.jsonl")
        actions = list(ACTIONS)
        rng.shuffle(actions)
        sample = dict(zip(rng.sample(range(size), len(actions)), actions))
        first = set()
        if 0 in sample:
            free = next(i for i in range(1, size) if i not in sample)
            sample[free] = sample[0]
        sample[0] = "origin"
        new_index = next(i for i, action in sample.items() if action == "new")
        for i in range(size):
            time = i * 90 * DAY // size
            day = time // DAY
            phase = (day >= 54) + (day >= 63) + (day >= 72)
            if args.maturity_gaps:
                time += phase * 30 * DAY
            challenge = sample.get(i)
            active = actors * (8 + (day >= 36) + (day >= 72)) // 10
            sender = rng.randrange(active)
            if challenge == "cluster":
                sender = rng.randrange(8)
            if challenge in ("repeat", "origin"):
                sender = 10
            if challenge == "shared_device":
                sender = 0
            recipient = rng.randrange(active - 1)
            recipient += recipient >= sender
            recurring = challenge in ("repeat", "origin") or (
                day % 30 < 4 and rng.random() < 0.45
            )
            if recurring:
                recipient = actors + sender % args.merchants
            elif rng.random() < 0.22:
                recipient = rng.randrange(actors, count)
            if challenge == "hub" or (not challenge and rng.random() < 0.09):
                recipient = actors
            if challenge == "cluster" or (
                not challenge and sender < 8 and rng.random() < 0.6
            ):
                recipient = (sender + 1) % 8
            if challenge == "new":
                sender, recipient = 11, 12
            elif i < new_index and (sender, recipient) == (11, 12):
                recipient = 13
            pair = sender * count + recipient
            novel = pair not in first
            first.add(pair)
            amount = (
                (sender % 10 + 1) * 100000
                if recurring
                else int(rng.lognormvariate(5.6, 1)) * 1000
            )
            if challenge == "expense" or rng.random() < 0.01:
                amount *= 20
            amount = max(1000, min(amount, 999999000))
            delay = (
                rng.randrange(60, DAY)
                if challenge == "late" or rng.random() < 0.025
                else 0
            )
            intent = uid()
            device = devices[sender % households]
            if challenge == "session" or (
                challenge != "shared_device" and rng.random() < 0.08
            ):
                device = uid()
            if challenge == "origin":
                delay = 0
                device = devices[10 % households]
            elif challenge == "shared_device":
                device = devices[10 % households]
            consent = rng.random() >= args.missingness
            if challenge in ("impersonation", "pending", "malformed"):
                consent = args.missingness < 1
            evidence_id = uid() if consent else None
            clue = 1 if challenge == "impersonation" else rng.randrange(3)
            if consent:
                text = TEXT[phase][clue] + f"\nMã mẫu {rng.randrange(100000, 1000000)}"
                emit(
                    items,
                    tenant_id=tenant,
                    evidence_id=evidence_id,
                    intent_id=intent,
                    consent=True,
                    text=text,
                    available_at=stamp(time + (600 if challenge == "pending" else 0)),
                )
            attempt = dict(
                schema_version=1,
                tenant_id=tenant,
                intent_id=intent,
                sender_id=accounts[sender],
                recipient_id=accounts[recipient],
                amount_vnd=amount,
                event_time=stamp(time),
                available_at=stamp(time + delay),
                device_id=device,
                evidence_id=evidence_id,
            )
            emit(transfers, **attempt)
            weight = (0.4, 1.9, 0.7)[clue] * (2 if sender < 8 else 1)
            label = (
                "positive" if labels.random() < args.prevalence * weight else "negative"
            )
            if (
                challenge in ("invoice_dispute", "cancel_warning", "report")
                or labels.random() < 0.04
            ):
                label = "unknown"
            if challenge == "retraction":
                label = "revoked"
            if challenge in ("expense", "shared_device"):
                label = "negative"
            if args.maturity_gaps and phase < 3:
                emit(attempts, **attempt)
                emit(
                    outcomes,
                    intent_id=intent,
                    split=SPLITS[phase],
                    label=label,
                    known_at=None if label == "unknown" else stamp(time + 30 * DAY),
                )
            emit(
                oracle,
                intent_id=intent,
                label=label,
                known_at=None if label == "unknown" else stamp(time + 30 * DAY),
                split=SPLITS[phase],
                household=sender % households,
                template=phase * 3 + clue if consent else None,
                first_contact=novel,
                consent=consent,
            )
            if challenge and challenge != "origin":
                emit(
                    scenarios,
                    intent_id=intent,
                    scenario=challenge,
                    actions=ACTIONS[challenge],
                )
    files = {"transfers.jsonl": size, "accounts.jsonl": count}
    with (runtime / "manifest.json").open("x") as out:
        emit(
            out,
            schema_version=1,
            tenant_id=tenant,
            counts=files,
            sha256={f: digest(runtime / f) for f in files},
        )
    if args.maturity_gaps:
        with (development / "manifest.json").open("x") as out:
            emit(
                out,
                tenant_id=tenant,
                generator=digest(Path(__file__)),
                profile=(
                    "development-gaps-1m-v1"
                    if args.profile == "development-1m"
                    else "development-gaps-v1"
                ),
                cutoff=stamp(162 * DAY),
                sha256={
                    f: digest(development / f)
                    for f in ("attempts.jsonl", "outcomes.jsonl")
                },
            )
    if args.font:
        render(evidence, args.font)
    metadata = {k: v for k, v in vars(args).items() if k not in ("font", "output")}
    metadata["font_sha256"] = digest(args.font) if args.font else None
    checks = {
        p.relative_to(root).as_posix(): digest(p)
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }
    with (offline / "manifest.json").open("x") as out:
        emit(out, generator=digest(Path(__file__)), config=metadata, sha256=checks)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profile", choices=PROFILES, default="dev")
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument(
        "--maturity-gaps",
        action="store_true",
        help="Separate the four development partitions by 30 idle days each",
    )
    parser.add_argument("--accounts", type=int)
    parser.add_argument("--households", type=int)
    parser.add_argument("--merchants", type=int, default=20)
    parser.add_argument("--prevalence", type=float, default=0.02)
    parser.add_argument("--missingness", type=float, default=0.8)
    parser.add_argument(
        "--font", type=Path, help="Render PNGs with a Vietnamese TrueType font"
    )
    args = parser.parse_args()
    if (
        not 0 <= args.prevalence <= 1
        or not 0 <= args.missingness <= 1
        or args.merchants < 1
    ):
        parser.error("invalid probability or merchant count")
    if args.profile == "development-1m":
        args.maturity_gaps = True
    elif args.maturity_gaps and args.profile != "dev":
        parser.error("maturity gaps require the development profile")
    if args.output.exists():
        parser.error("output already exists")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as work:
        root = Path(work) / "world"
        root.mkdir()
        generate(root, args)
        root.rename(args.output)


if __name__ == "__main__":
    main()
