import unittest
from pipeline.evidence.restore import seal, open_manifest


class ManifestTest(unittest.TestCase):
    def test_requires_external_checkpoint_tenant_and_key(self):
        key = b"a" * 32
        tenant = "00000000-0000-4000-8000-000000000001"
        data = {"withdrawals": [], "deletions": []}
        blob, pin = seal(data, key, tenant)
        self.assertEqual(open_manifest(blob, key, tenant, pin), data)
        for args in (
            (blob, b"b" * 32, tenant, pin),
            (blob, key, tenant[:-1] + "2", pin),
            (blob, key, tenant, "0" * 64),
            (blob[:-1], key, tenant, pin),
        ):
            with self.assertRaises(ValueError):
                open_manifest(*args)
