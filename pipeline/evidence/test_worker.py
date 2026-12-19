import unittest
from pipeline.evidence.worker import derive


class DeriveTests(unittest.TestCase):
    def test_only_redacted_codes_boxes_and_tenant_digests(self):
        words = [
            {"text": t, "confidence": 0.9, "box": [i, 2, 3, 4]}
            for i, t in enumerate(
                [
                    "Mật",
                    "khẩu",
                    "OTP:",
                    "123456",
                    "chuyển",
                    "khoản",
                    "khẩn",
                    "cấp",
                    "https://unknown.invalid/secret",
                ]
            )
        ]
        raw = {"words": words, "qr": ["https://fraud.invalid/", "not-a-url"]}
        result = derive(raw, b"x" * 32, "t1")
        self.assertEqual(
            [s["code"] for s in result["spans"]],
            ["PASSWORD", "OTP", "TRANSFER", "URGENCY", "LINK"],
        )
        self.assertEqual(result["spans"][0]["box"], [0, 2, 4, 4])
        self.assertEqual(
            [e["reputation"] for e in result["entities"]],
            ["UNKNOWN", "FLAGGED", "UNKNOWN"],
        )
        self.assertNotIn("123456", str(result))
        self.assertNotIn("secret", str(result))
        self.assertNotEqual(
            result["entities"], derive(raw, b"x" * 32, "t2")["entities"]
        )
        self.assertTrue(derive({"words": [], "qr": []}, b"x" * 32, "t1")["uncertain"])

    def test_invalid_decoder_output(self):
        for value in (1.01, -1, float("nan"), True):
            with self.assertRaises(ValueError):
                derive(
                    {
                        "words": [
                            {"text": "OTP", "confidence": value, "box": [0, 0, 1, 2]}
                        ],
                        "qr": [],
                    },
                    b"x" * 32,
                    "t1",
                )

    def test_overflow_preserves_flagged_qr_and_abstains(self):
        word = dict(text="https://unknown.invalid/", confidence=0.99, box=[1, 2, 3, 4])
        result = derive(
            dict(words=[word] * 65, qr=["https://fraud.invalid/"]), b"x" * 32, "t1"
        )
        self.assertTrue(result["uncertain"])
        self.assertEqual(len(result["spans"]), 64)
        self.assertEqual(len(result["entities"]), 16)
        self.assertEqual(result["entities"][0]["reputation"], "FLAGGED")
