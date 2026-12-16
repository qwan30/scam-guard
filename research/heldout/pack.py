"""Independent synthetic challenge. Only the evaluation custodian runs this module."""

import argparse
import hashlib
import hmac
import itertools
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

VERSION = "heldout-v1"
FAMILIES = ("community-library", "stage-costume", "ceramics-class", "tree-nursery")
CONTEXT = ("Mượn sách", "Trang phục sân khấu", "Lớp gốm", "Cây giống")


def encode(row):
    return (
        json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        + "\n"
    ).encode()


def build(key):
    if len(key) != 32:
        raise ValueError("expected 32 private random bytes")

    cases, oracle = [], {}
    design = itertools.product(
        range(4),
        (90000, 450000, 6000000),
        (False, True),
        range(5),
        ("benign", "app", "unknown"),
        range(4),
    )
    for i, (family, amount, warm, mode, truth, repeat) in enumerate(design):

        def draw(field, index=i):
            msg = f"{VERSION}/{index}/{field}".encode()
            return int.from_bytes(hmac.digest(key, msg, "sha256"), "big")

        def uid(field):
            return str(UUID(int=draw(field) >> 128, version=4))

        day = draw("day") % 90
        decision = datetime(2031, 1, 1, tzinfo=UTC) + timedelta(
            days=day, seconds=draw("time") % 86400
        )

        def stamp(minutes, decision=decision):
            return (
                (decision - timedelta(minutes=minutes))
                .isoformat()
                .replace("+00:00", "Z")
            )

        case_id = uid("case")
        recipient = uid("recipient")
        history = []
        if warm:
            for j in range(1 + draw("visits") % 4):
                age = (7 - j) * 1440
                history.append(
                    {
                        "recipient_id": recipient,
                        "event_time": stamp(age),
                        "available_at": stamp(age - 5),
                        "amount_vnd": amount,
                    }
                )
        evidence = []
        if mode:
            context = CONTEXT[family]
            if mode == 2:
                context = ("Muon sach", "Trang phuc SK", "Lop gom", "Cay giong")[family]
            if mode == 3:
                context = context[:4] + "…"
            mismatch = (
                draw("source") % 10 < {"benign": 2, "app": 7, "unknown": 5}[truth]
            )
            for j in range(2 if mode == 4 else 1):
                marker = "khác" if mismatch ^ bool(j) else "trùng"
                evidence.append(
                    {
                        "id": uid(f"ref{j}"),
                        "available_at": stamp(2 - j),
                        "text": f"[Mô phỏng] {context}. Mã phiếu {marker}.",
                    }
                )
        session_age = draw("session") % (12 if day >= 60 else 60)
        cases.append(
            {
                "case_id": case_id,
                "intent_id": uid("intent"),
                "sender_id": uid("sender"),
                "recipient_id": recipient,
                "amount_vnd": amount,
                "decision_time": stamp(0),
                "history": history,
                "evidence": evidence,
                "session_age_days": session_age,
            }
        )
        observed = draw("observation") % 100
        oracle[case_id] = {
            "truth": truth,
            "family": FAMILIES[family],
            "evidence_ids": [e["id"] for e in evidence],
            "mature_at": stamp(-30 * 1440),
            "observed_if_allowed": observed < 35,
            "observed_if_reviewed": observed < 85,
        }

    data = b"".join(map(encode, sorted(cases, key=lambda c: c["decision_time"])))
    manifest = encode(
        {
            "version": VERSION,
            "author": "holdout-agent",
            "count": len(cases),
            "use": "synthetic evaluation only",
            "sha256": hashlib.sha256(data).hexdigest(),
            "commitment": hmac.digest(key, encode(oracle), "sha256").hex(),
        }
    )
    return data, manifest, oracle


def publish(directory, key):
    data, manifest, _ = build(key)
    directory.mkdir()
    (directory / "cases.jsonl").write_bytes(data)
    pending = directory / ".pending"
    pending.write_bytes(manifest)
    pending.rename(directory / "manifest.json")


def answers(directory, key):
    data, manifest, oracle = build(key)
    if (directory / "manifest.json").read_bytes() != manifest or (
        directory / "cases.jsonl"
    ).read_bytes() != data:
        raise ValueError("held-out pack mismatch")
    return oracle


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("private_seed", type=Path)
    args = parser.parse_args()
    publish(args.output, args.private_seed.read_bytes())
