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
