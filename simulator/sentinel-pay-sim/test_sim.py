import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


def rows(path):
    with path.open(encoding="utf8") as src:
        return [json.loads(line) for line in src]


class World(unittest.TestCase):
    def test_replay(self):
        with tempfile.TemporaryDirectory() as folder:
            hashes = []
            for name in ("first", "second"):
                dest = Path(folder) / "deep" / name
                subprocess.run(
                    [
                        sys.executable,
                        str(Path(__file__).with_name("generate.py")),
                        "--output",
                        str(dest),
                        "--seed",
                        "42",
                    ],
                    check=True,
                )
                runtime = dest / "runtime"
                meta = json.loads((runtime / "manifest.json").read_text())
                self.assertEqual(
                    set(p.name for p in runtime.iterdir()),
                    {"manifest.json", "accounts.jsonl", "transfers.jsonl"},
                )
                for file, digest in meta["sha256"].items():
                    self.assertEqual(
                        hashlib.sha256((runtime / file).read_bytes()).hexdigest(),
                        digest,
                    )
                hashes.append((dest / "offline" / "manifest.json").read_bytes())
            self.assertEqual(*hashes)
            accounts = {a["account_id"] for a in rows(runtime / "accounts.jsonl")}
            tx = rows(runtime / "transfers.jsonl")
            self.assertEqual((len(accounts), len(tx)), (1000, 20000))
            self.assertEqual(len({t["intent_id"] for t in tx}), len(tx))
            for t in tx:
                self.assertTrue({t["sender_id"], t["recipient_id"]} <= accounts)
                self.assertNotEqual(t["sender_id"], t["recipient_id"])
                self.assertLessEqual(t["event_time"], t["available_at"])
                self.assertFalse(t.keys() & {"seed", "scenario", "label"})
            truth = rows(dest / "offline" / "oracle.jsonl")
            self.assertEqual(
                [t["intent_id"] for t in tx], [t["intent_id"] for t in truth]
            )
            self.assertEqual(
                {t["split"] for t in truth},
                {"train", "validation", "calibration", "final"},
            )
            self.assertTrue(
                {"positive", "negative", "unknown", "revoked"}
                <= {t["label"] for t in truth}
            )
            evidence = rows(dest / "evidence" / "items.jsonl")
            self.assertGreaterEqual(len(evidence), 2000)
            self.assertEqual(
                {t["evidence_id"] for t in tx if t["evidence_id"]},
                {e["evidence_id"] for e in evidence},
            )
            self.assertTrue(all(e["consent"] for e in evidence))
            scripts = rows(dest / "offline" / "scenarios.jsonl")
            self.assertEqual(len(set(s["scenario"] for s in scripts)), 23)
            by_id = {t["intent_id"]: t for t in truth}
            challenges = {s["scenario"]: by_id[s["intent_id"]] for s in scripts}
            self.assertFalse(challenges["repeat"]["first_contact"])
            self.assertTrue(challenges["new"]["first_contact"])
            self.assertEqual(challenges["cancel_warning"]["label"], "unknown")
            self.assertEqual(challenges["retraction"]["label"], "revoked")

    def test_reserved_contacts(self):
        for accounts, merchants in ((101, 1), (120, 20)):
            with (
                self.subTest(accounts=accounts),
                tempfile.TemporaryDirectory() as folder,
            ):
                dest = Path(folder) / "world"
                subprocess.run(
                    [
                        sys.executable,
                        str(Path(__file__).with_name("generate.py")),
                        "--output",
                        str(dest),
                        "--seed",
                        "42",
                        "--accounts",
                        str(accounts),
                        "--merchants",
                        str(merchants),
                        "--households",
                        "100",
                    ],
                    check=True,
                )
                scripts = {
                    s["scenario"]: s["intent_id"]
                    for s in rows(dest / "offline/scenarios.jsonl")
                }
                transfers = rows(dest / "runtime/transfers.jsonl")
                for index, t in enumerate(transfers):
                    if t["intent_id"] == scripts["new"]:
                        self.assertFalse(
                            any(
                                p["sender_id"] == t["sender_id"]
                                and p["recipient_id"] == t["recipient_id"]
                                for p in transfers[:index]
                            )
                        )
                    if t["intent_id"] == scripts["shared_device"]:
                        self.assertTrue(
                            any(
                                p["sender_id"] != t["sender_id"]
                                and p["device_id"] == t["device_id"]
                                and p["available_at"] <= t["event_time"]
                                for p in transfers[:index]
                            )
                        )
