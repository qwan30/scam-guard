"""Causal features for simulator attempts in event order. History is [t-window,t)."""

from collections import Counter
from datetime import datetime, timedelta
from hashlib import sha256
from heapq import heappop, heappush
import json

DAY = timedelta(days=1)
MONTH = 30 * DAY
PAYEE = ("MATCH", "CLOSE_MATCH", "NO_MATCH", "UNAVAILABLE")
IDENTIFIERS = ("tenant_id", "intent_id", "sender_id", "recipient_id", "device_id")
ALLOWED = set(IDENTIFIERS) | {
    "schema_version",
    "event_time",
    "available_at",
    "amount_vnd",
    "evidence_id",
    "payee_status",
    "payee_available_at",
    "payee_expires_at",
}


def _time(value):
    if not isinstance(value, str):
        raise ValueError("timestamp")
    result = datetime.fromisoformat(value)
    if result.utcoffset() != timedelta(0):
        raise ValueError("UTC required")
    return result


def _payee(row, now):
    status = row.get("payee_status")
    available = row.get("payee_available_at")
    until = row.get("payee_expires_at")
    if (
        status not in PAYEE
        or not available
        or _time(available) > now
        or not until
        or _time(until) <= now
    ):
        status = "UNAVAILABLE"
    return tuple(int(status == name) for name in PAYEE)


def rows(transfers):
    """Yield each tenant-intent once. The current amount is supplied by the request.

    available_at gates use in other attempts. Cold means no prior available sender
    history since stream start, including attempts older than 30 days.
    """
    seen = {}
    senders = set()
    pending = []
    daily = []
    monthly = []
    counts, volume, inbound, pairs, devices = (Counter() for _ in range(5))
    previous = None
    for index, row in enumerate(transfers):
        if row.keys() - ALLOWED or any(
            not isinstance(row.get(k), str) or not row[k] for k in IDENTIFIERS
        ):
            raise ValueError("invalid runtime fields")
        tenant, intent, sender, recipient, device = (row[k] for k in IDENTIFIERS)
        amount = row["amount_vnd"]
        if type(amount) is not int or amount <= 0:
            raise ValueError("amount")
        key = tenant, intent
        digest = sha256(
            json.dumps(row, sort_keys=True, allow_nan=False).encode()
        ).digest()
        if key in seen:
            if seen[key] != digest:
                raise ValueError("conflicting duplicate")
            continue
        seen[key] = digest
        now = _time(row["event_time"])
        available = _time(row["available_at"])
        if available < now or (previous is not None and now < previous):
            raise ValueError("invalid event order or availability")
        previous = now
        while pending and pending[0][0] <= now and pending[0][1] < now:
            _, at, n, s, r, d, value = heappop(pending)
            senders.add(s)
            if at >= now - DAY:
                counts[s] += 1
                volume[s] += value
                inbound[r] += 1
                heappush(daily, (at, n, s, r, value))
            if at >= now - MONTH:
                pairs[s, r] += 1
                devices[s, d] += 1
                heappush(monthly, (at, n, s, r, d))
        while daily and daily[0][0] < now - DAY:
            _, _, s, r, value = heappop(daily)
            counts[s] -= 1
            volume[s] -= value
            inbound[r] -= 1
        while monthly and monthly[0][0] < now - MONTH:
            _, _, s, r, d = heappop(monthly)
            pairs[s, r] -= 1
            devices[s, d] -= 1
            if not pairs[s, r]:
                del pairs[s, r]
            if not devices[s, d]:
                del devices[s, d]
        src = (tenant, sender)
        dst = (tenant, recipient)
        yield (
            intent,
            (
                amount,
                counts[src],
                volume[src],
                inbound[dst],
                pairs[src, dst],
                int(devices[src, device] > 0),
                *_payee(row, now),
                int(src not in senders),
            ),
        )
        heappush(pending, (available, now, index, src, dst, device, amount))
