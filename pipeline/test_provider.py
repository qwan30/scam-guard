import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import pytest
from pipeline.provider import Statement, DOMAIN, compare


@pytest.mark.parametrize(
    "reason", ["DETAIL_MISMATCH", "AFTER_WATERMARK", "PROVIDER_ONLY"]
)
def test_unknown_survives_other_exceptions(reason):
    key = Ed25519PrivateKey.generate()
    tenant, ref, transfer = uuid4(), uuid4(), uuid4()
    cutoff = datetime.now(UTC)
    watermark = cutoff - timedelta(seconds=10)
    row = dict(
        reference=str(ref),
        transfer_id=str(transfer),
        amount_minor=5000,
        currency="VND",
        status="UNKNOWN",
    )
    raw = json.dumps(
        dict(
            tenant=str(tenant),
            watermark=watermark.isoformat(),
            complete=True,
            records=[row],
        )
    ).encode()
    statement = Statement(
        raw, key.sign(DOMAIN + raw), key.public_key().public_bytes_raw(), tenant, cutoff
    )
    payments = (
        []
        if reason == "PROVIDER_ONLY"
        else [
            (
                ref,
                transfer,
                5001 if reason == "DETAIL_MISMATCH" else 5000,
                "VND",
                cutoff if reason == "AFTER_WATERMARK" else watermark,
            )
        ]
    )
    result = compare(payments, statement, cutoff)
    assert result["issues"] == {reason: 1}
    assert result["exceptions"][0]["provider_status"] == "UNKNOWN"
    assert result["exceptions"][0]["provider_amount_minor"] == 5000


@pytest.mark.parametrize(
    "status,expected", [("SETTLED", True), ("UNKNOWN", False), ("FAILED", False)]
)
def test_targeted_settlement_proof(status, expected):
    key = Ed25519PrivateKey.generate()
    tenant, ref, transfer = uuid4(), uuid4(), uuid4()
    cutoff = datetime.now(UTC)
    row = dict(
        reference=str(ref),
        transfer_id=str(transfer),
        amount_minor=5000,
        currency="VND",
        status=status,
    )
    raw = json.dumps(
        dict(
            tenant=str(tenant),
            watermark=cutoff.isoformat(),
            complete=True,
            records=[row],
        )
    ).encode()
    statement = Statement(
        raw, key.sign(DOMAIN + raw), key.public_key().public_bytes_raw(), tenant, cutoff
    )
    payments = [(ref, transfer, 5000, "VND", cutoff)]
    assert compare(payments, statement, cutoff, target=ref).get("settlement") == (
        row if expected else None
    )
    assert "settlement" not in compare(payments, statement, cutoff, target=uuid4())
    assert "settlement" not in compare(payments, statement, cutoff)
    reversal = uuid4()
    result = compare(
        payments, statement, cutoff, target=ref, reversals={ref: (reversal, cutoff)}
    )
    if status == "FAILED":
        assert result["compensated"] == 1 and not result["exceptions"]
        assert result["compensation"] == dict(row, posting_id=str(reversal))
    else:
        assert (
            result["compensated"] == 0
            and result["exceptions"][0]["provider_status"] == status
        )
        assert "settlement" not in result
    assert compare(
        payments,
        statement,
        cutoff,
        reversals={ref: (reversal, cutoff + timedelta(seconds=1))},
    )["exceptions"]
