"""Read-only, tenant-bound signed sandbox provider statement and reference lookup."""

import hashlib
import json
from collections import Counter
from datetime import datetime, timedelta
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

DOMAIN = b"sentinel/mock-settlement/v1\0"


def require(ok):
    if not ok:
        raise ValueError("invalid provider statement")


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs))
    return obj


class Statement:
    def __init__(self, raw, signature, public_key, tenant, cutoff):
        try:
            Ed25519PublicKey.from_public_bytes(public_key).verify(
                signature, DOMAIN + raw
            )
        except InvalidSignature as exc:
            raise ValueError("invalid provider signature") from exc
        doc = json.loads(raw.decode("utf8"), object_pairs_hook=unique)
        require(
            set(doc) == {"tenant", "watermark", "records", "complete"}
            and doc["tenant"] == str(tenant)
            and doc["complete"] is True
        )
        self.watermark = datetime.fromisoformat(doc["watermark"])
        require(
            self.watermark.utcoffset() == timedelta(0)
            and timedelta(0) <= cutoff - self.watermark <= timedelta(minutes=5)
        )
        self.digest = hashlib.sha256(raw).hexdigest()
        self.rows = {}
        require(type(doc["records"]) is list)
        for row in doc["records"]:
            require(
                type(row) is dict
                and set(row)
                == {"reference", "transfer_id", "amount_minor", "currency", "status"}
            )
            for field in ("reference", "transfer_id"):
                require(
                    type(row[field]) is str
                    and str(UUID(row[field])) == row[field]
                    and UUID(row[field]).int
                )
            require(
                type(row["amount_minor"]) is int
                and 0 < row["amount_minor"] <= 9007199254740991
            )
            require(
                row["status"] in ("SETTLED", "FAILED", "UNKNOWN")
                and row["currency"] == "VND"
            )
            require(row["reference"] not in self.rows)
            self.rows[row["reference"]] = row

    def lookup(self, reference):
        return self.rows.get(reference)


def compare(payments, statement, cutoff, *, target=None, reversals=None):
    proof = {}
    remaining = set(statement.rows)
    issues = Counter()
    amounts = Counter()
    exceptions = []
    matched = 0
    compensated = 0
    reversals = reversals or {}
    for posting, transfer, amount, currency, posted in payments:
        ref = str(posting)
        row = statement.lookup(ref)
        remaining.discard(ref)
        if posted > statement.watermark:
            reason = "AFTER_WATERMARK"
        elif row is None:
            reason = "NOT_FOUND"
        elif (row["transfer_id"], row["amount_minor"], row["currency"]) != (
            str(transfer),
            amount,
            currency,
        ):
            reason = "DETAIL_MISMATCH"
        elif posting in reversals:
            reversal, reversed_at = reversals[posting]
            if reversed_at > statement.watermark:
                reason = "AFTER_WATERMARK"
            elif row["status"] == "FAILED":
                compensated += 1
                if target == posting:
                    proof["compensation"] = dict(row, posting_id=str(reversal))
                continue
            else:
                reason = "UNKNOWN" if row["status"] == "UNKNOWN" else "DETAIL_MISMATCH"
        elif row["status"] != "SETTLED":
            reason = row["status"]
        else:
            if posting == target:
                proof["settlement"] = dict(row)
            matched += 1
            continue
        issues[reason] += 1
        amounts[currency] += amount
        exceptions.append(
            dict(
                reference=ref,
                reason=reason,
                core_amount_minor=amount,
                core_currency=currency,
                provider_transfer_id=row["transfer_id"] if row else None,
                provider_status=row["status"] if row else None,
                provider_amount_minor=row["amount_minor"] if row else None,
                provider_currency=row["currency"] if row else None,
                age_seconds=max(0, int((cutoff - posted).total_seconds())),
            )
        )
    for ref in sorted(remaining):
        issues["PROVIDER_ONLY"] += 1
        amounts["VND"] += statement.lookup(ref)["amount_minor"]
        row = statement.lookup(ref)
        exceptions.append(
            dict(
                reference=ref,
                reason="PROVIDER_ONLY",
                age_seconds=None,
                core_amount_minor=None,
                core_currency=None,
                provider_status=row["status"],
                provider_amount_minor=row["amount_minor"],
                provider_currency=row["currency"],
            )
        )
    return dict(
        statement_sha256=statement.digest,
        watermark=statement.watermark.isoformat(),
        **proof,
        matched=matched,
        compensated=compensated,
        issues=dict(issues),
        unmatched_minor=dict(amounts),
        exceptions=exceptions,
    )
