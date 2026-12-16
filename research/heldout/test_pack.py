import json
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

from pack import answers, publish


class PackTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.pack = self.root / "public"
        self.key = b"x" * 32
        publish(self.pack, self.key)

    def test_blind_overlap(self):
        self.assertEqual(
            {"manifest.json", "cases.jsonl"}, {p.name for p in self.pack.iterdir()}
        )
        cases = (self.pack / "cases.jsonl").read_text("utf8")
        for term in ("seed", "truth", "family", "label", "scenario", "ambiguous"):
            self.assertNotIn(term, cases)
        labels = answers(self.pack, self.key)
        rows = [json.loads(line) for line in cases.splitlines()]
        self.assertEqual(len(rows), len(labels))
        self.assertGreaterEqual(
            sum(a["truth"] == "unknown" for a in labels.values()), 30
        )
        strata = defaultdict(set)
        for row in rows:
            answer = labels[row["case_id"]]
            strata[row["amount_vnd"], bool(row["history"]), bool(row["evidence"])].add(
                answer["truth"]
            )
            self.assertEqual(answer["evidence_ids"], [e["id"] for e in row["evidence"]])
            self.assertTrue(
                all(
                    e["available_at"] <= row["decision_time"]
                    for e in row["history"] + row["evidence"]
                )
            )
        self.assertGreater(len(strata), 5)
        self.assertTrue(all(len(s) == 3 for s in strata.values()))

    def test_reproducible(self):
        copy = self.root / "copy"
        publish(copy, self.key)
        for path in self.pack.iterdir():
            self.assertEqual(path.read_bytes(), (copy / path.name).read_bytes())
        with self.assertRaises(FileExistsError):
            publish(copy, self.key)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            publish(self.root / "bad", b"short")
        with self.assertRaises(ValueError):
            answers(self.pack, b"z" * 32)
        for name in ("manifest.json", "cases.jsonl"):
            path = self.pack / name
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.assertRaises(ValueError):
                answers(self.pack, self.key)
            path.write_bytes(original)
