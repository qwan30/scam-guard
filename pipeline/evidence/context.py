"""Parse sandbox payment candidates. Checksums detect corruption only."""

import binascii
import hmac
import re


def account_key(secret: bytes, tenant: str, institution: str, account: str) -> str:
    if len(secret) < 32 or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", tenant):
        raise ValueError("invalid account scope")
    if institution not in {"970436", "BANK01"} or not re.fullmatch(
        r"[0-9]{4,19}", account
    ):
        raise ValueError("invalid destination")
    return hmac.digest(
        secret, f"account-v1/{tenant}/{institution}/{account}".encode(), "sha256"
    ).hex()


def _fields(data: str) -> dict[str, str]:
    result = {}
    while data:
        if len(data) < 4 or not data[:4].isdigit():
            raise ValueError("bad TLV header")
        tag, size = data[:2], int(data[2:4])
        if not size or tag in result or size + 4 > len(data):
            raise ValueError("invalid TLV")
        result[tag], data = data[4 : 4 + size], data[4 + size :]
    return result


def _vietqr(value: str):
    if not value.isascii() or not value.isprintable() or len(value) > 4096:
        raise ValueError("unsupported encoding")
    fields = _fields(value)
    if (
        not value.startswith("000201")
        or value[-8:-4] != "6304"
        or fields.get("63") != f"{binascii.crc_hqx(value[:-4].encode(), 65535):04X}"
        or fields.keys()
        - {"00", "01", "38", "52", "53", "54", "58", "59", "60", "62", "63"}
        or fields.get("01") not in {"11", "12"}
        or fields.get("53") != "704"
        or fields.get("58") != "VN"
    ):
        raise ValueError("unsupported payment")
    if "62" in fields:
        _fields(fields["62"])
    merchant = _fields(fields.get("38", ""))
    bank = _fields(merchant.get("01", ""))
    if (
        merchant.keys() != {"00", "01", "02"}
        or merchant["00"] != "A000000727"
        or merchant["02"] != "QRIBFTTA"
        or bank.keys() != {"00", "01"}
        or not re.fullmatch("[0-9]{6}", bank["00"])
    ):
        raise ValueError("unsupported destination")
    return bank["00"], bank["01"], fields.get("54")


def _ocr(value: str):
    match = re.fullmatch(
        r"SG:([A-Z0-9_]{2,24}):([0-9]{4,19})(?::([0-9]{1,13}):VND)?", value
    )
    if not match:
        raise ValueError("invalid SG destination")
    return match.groups()


def extract(words: list[dict], qr: list[str], secret: bytes, tenant: str) -> list[dict]:
    """Use validated decoder words. Preserve each observation for conflict checks."""
    if len(secret) < 32:
        raise ValueError("short account secret")
    items = []
    candidates = ((w["text"], w) for w in words if w["text"].upper().startswith("SG:"))
    codes = ((v, None) for v in qr if v.startswith("0002") or "A000000727" in v)
    for value, word in (*candidates, *codes):
        confidence = word["confidence"] if word else 1
        item = dict(
            source="OCR" if word else "QR",
            parser="sg-ocr-v1" if word else "vietqr-v1",
            box=word["box"] if word else None,
            confidence=confidence,
            institution=None,
            account_key=None,
            amount_minor=None,
            currency=None,
            status="INVALID",
        )
        if len(items) == 16:
            return [dict(item, status="UNCERTAIN")]
        items.append(item)
        try:
            institution, account, amount = (_ocr if word else _vietqr)(value)
            key = account_key(secret, tenant, institution, account)
        except ValueError:
            continue
        if amount is not None and not re.fullmatch(r"[1-9][0-9]{0,12}", amount):
            continue
        if confidence < 0.9:
            item["status"] = "UNCERTAIN"
            continue
        item.update(
            status="OK",
            institution=institution,
            account_key=key,
            amount_minor=int(amount) if amount else None,
            currency="VND" if amount else None,
        )
    return items
