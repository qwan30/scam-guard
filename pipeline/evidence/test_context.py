import binascii

import pytest

from pipeline.evidence.context import extract

SECRET = bytes(range(32))
TAG = "SG:970436:00123456:50000:VND"


def word(text=TAG, confidence=0.95):
    return {"text": text, "confidence": confidence, "box": [3, 1, 20, 10]}


def tlv(tag, value):
    return f"{tag}{len(value):02}{value}"


def payload(extra="", account="00123456", service="QRIBFTTA"):
    bank = tlv("00", "970436") + tlv("01", account)
    merchant = tlv("00", "A000000727") + tlv("01", bank) + tlv("02", service)
    text = "000201010212" + tlv("38", merchant) + "5303704" + extra + "5802VN6304"
    return text + f"{binascii.crc_hqx(text.encode(), 65535):04X}"


def test_same_destination_across_sources():
    data = extract([word()], [payload("540550000")], SECRET, "t")
    ocr, qr = data
    assert ocr["account_key"] == qr["account_key"]
    assert len(ocr["account_key"]) == 64
    assert "00123456" not in repr(data)
    assert ocr["box"] == word()["box"] and qr["box"] is None
    for item in data:
        assert item["institution"] == "970436"
        assert item["status"] == "OK"
        assert item["amount_minor"] == 50000 and item["currency"] == "VND"
    assert extract([word()], [], SECRET, "u")[0]["account_key"] != qr["account_key"]
    assert (
        extract([], [payload(account="123456")], SECRET, "t")[0]["account_key"]
        != qr["account_key"]
    )


@pytest.mark.parametrize(
    "qr",
    [
        payload()[:-1],
        payload().replace("970436", "970437"),
        payload("5401154012"),
        payload("54031.2"),
        payload("5303840"),
        payload("549912"),
        payload(service="QRIBFTTC"),
        payload(account="123٤56"),
    ],
)
def test_invalid_payment_qr(qr):
    (item,) = extract([], [qr], SECRET, "t")
    assert item["status"] == "INVALID"
    assert all(
        item[k] is None
        for k in ("institution", "account_key", "amount_minor", "currency")
    )


def test_unrelated_conflicts_and_abstention():
    assert not extract([word("OTP")], ["https://fraud.invalid"], SECRET, "t")
    a, b = extract([word()], [payload("54011")], SECRET, "t")
    assert a["amount_minor"] != b["amount_minor"]
    assert extract([], [payload()], SECRET, "t")[0]["amount_minor"] is None
    weak, broken = extract([word(confidence=0.7), word(TAG[:-2])], [], SECRET, "t")
    assert weak["status"] == "UNCERTAIN" and weak["account_key"] is None
    assert broken["status"] == "INVALID"
    overflow = extract([word()] * 17, [], SECRET, "t")
    assert 0 < len(overflow) <= 16 and all(x["status"] != "OK" for x in overflow)


def test_untrusted_institution_not_retained():
    bad, good = extract(
        [word("SG:00123456:00123456:5000:VND")], [payload()], SECRET, "t"
    )
    assert bad["status"] == "INVALID" and good["status"] == "OK"
    assert "00123456" not in repr([bad, good])
