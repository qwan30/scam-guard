from pathlib import Path
import tempfile
import unittest
from uuid import uuid4
from pipeline.evidence.purge import Archive, erase


class PurgeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.tenant, self.source, self.rid = (str(uuid4()) for _ in range(3))
        self.archive = Archive(self.root, self.tenant, b"x" * 32)
        self.archive.provision()
        self.item = dict(
            source_ref=self.source,
            source_revision=2,
            request_id=self.rid,
            effective_at="2026-12-19T12:00:00Z",
        )
        self.store = self.root / self.tenant
        self.rev = self.store / "EVIDENCE_CHECK" / self.source / "1"

    def test_immutable_journal(self):
        self.archive.record(self.item)
        self.archive.record(self.item)
        self.assertEqual(list(self.archive.records()), [self.item])
        with self.assertRaises(ValueError):
            self.archive.record(dict(self.item, source_revision=3))
        (self.store / (self.rid + ".json")).write_bytes(b"{}")
        with self.assertRaises(ValueError):
            list(self.archive.records())

    def test_partial_and_retry(self):
        self.rev.mkdir(parents=True)
        (self.store / ".store-id").write_text(self.tenant, encoding="ascii")
        raw = self.rev / str(uuid4())
        raw.write_bytes(b"image")
        temp = self.rev / "incoming-123.part"
        temp.write_bytes(b"temp")
        unknown = self.rev / "unexpected"
        unknown.touch()
        with self.assertRaises(ValueError):
            erase(self.root, self.tenant, self.source)
        self.assertTrue(raw.exists())
        unknown.unlink()
        erase(self.root, self.tenant, self.source)
        erase(self.root, self.tenant, self.source)
        self.assertFalse(raw.exists() or temp.exists())
        (self.store / ".store-id").unlink()
        with self.assertRaises(OSError):
            erase(self.root, self.tenant, self.source)

    def test_unknown_or_malformed_record_stops_restore(self):
        path = self.store / (self.rid + ".json")
        path.write_bytes(self.archive.encode({"source_revision": 1}))
        with self.assertRaises(ValueError):
            list(self.archive.records())
        path.rename(self.store / "renamed")
        with self.assertRaises(ValueError):
            list(self.archive.records())

    def test_wrong_mount_key_fails_closed(self):
        other = Archive(self.root, self.tenant, b"z" * 32)
        with self.assertRaises(ValueError):
            other.record(self.item)
        self.assertEqual(list(self.archive.records()), [])
