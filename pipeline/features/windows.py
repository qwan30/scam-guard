"""One-day attempted VND volume. Posted balances use ledger projections only."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from redis.exceptions import WatchError

DAY = timedelta(days=1)
LIMIT = 4096


def micros(value):
    if value.utcoffset() != timedelta(0):
        raise ValueError("UTC required")
    n = (value - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(microseconds=1)
    if abs(n) >= 2**53:
        raise ValueError("timestamp outside exact score range")
    return n


def canonical(value):
    if str(UUID(value)) != value:
        raise ValueError("noncanonical identifier")
    return value


@dataclass(frozen=True)
class Attempt:
    tenant_id: str
    sender_id: str
    intent_id: str
    event_time: datetime
    available_at: datetime
    amount_vnd: int
    revision: int = 1
    revoked: bool = False

    def __post_init__(self):
        for value in (self.tenant_id, self.sender_id, self.intent_id):
            canonical(value)
        if micros(self.event_time) > micros(self.available_at):
            raise ValueError("availability")
        if (
            any(
                type(n) is not int or not 0 < n < 2**63
                for n in (self.amount_vnd, self.revision)
            )
            or type(self.revoked) is not bool
        ):
            raise ValueError("invalid attempt")


def offline(rows, tenant, sender, decision):
    micros(decision)
    latest = {}
    seen = {}
    for row in rows:
        if (row.tenant_id, row.sender_id) != (tenant, sender):
            continue
        if decision - DAY <= row.event_time < decision and row.available_at <= decision:
            previous = latest.get(row.intent_id)
            if seen.setdefault((row.intent_id, row.revision), row) != row:
                raise ValueError("conflicting revision")
            if not previous or previous.revision < row.revision:
                latest[row.intent_id] = row
    amounts = [r.amount_vnd for r in latest.values() if not r.revoked]
    return len(amounts), sum(amounts)


def prefix(tenant):
    return "attempts:v1:{" + canonical(tenant) + "}:"


def project(cache, row):
    base = prefix(row.tenant_id)
    key = base + row.sender_id
    record = base + "intent:" + row.intent_id
    score = micros(row.event_time)
    identity = f"{row.sender_id}:{score}".encode()
    member = json.dumps(
        [
            row.intent_id,
            row.revision,
            micros(row.available_at),
            row.amount_vnd,
            row.revoked,
        ]
    ).encode()
    with cache.pipeline() as pipe:
        while True:
            try:
                pipe.watch(record)
                original, existing = pipe.hmget(record, "identity", str(row.revision))
                if original not in (None, identity) or existing not in (None, member):
                    raise ValueError("conflicting revision or identity")
                pipe.multi()
                pipe.hset(
                    record, mapping={"identity": identity, str(row.revision): member}
                )
                pipe.zadd(key, {member: score})
                pipe.execute()
                return
            except WatchError:
                continue


def online(cache, tenant, sender, decision):
    cutoff = micros(decision)
    members = cache.zrangebyscore(
        prefix(tenant) + canonical(sender),
        micros(decision - DAY),
        cutoff - 1,
        start=0,
        num=LIMIT + 1,
    )
    if len(members) > LIMIT:
        raise OverflowError("attempt history incomplete")
    latest = {}
    for member in members:
        intent, revision, available, amount, revoked = json.loads(member)
        if available <= cutoff and revision > latest.get(intent, (0, None))[0]:
            latest[intent] = (revision, None if revoked else amount)
    amounts = [v for _, v in latest.values() if v is not None]
    return len(amounts), sum(amounts)


def from_snapshot(snapshot, grant, release_digest):
    import hashlib

    import pyarrow.parquet as pq

    from pipeline.batch.publish import decode, digest, require

    raw = (snapshot / "manifest.json").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == release_digest, "release_digest")
    report = decode(raw)
    require(
        report["manifest_sha256"] == grant.manifest_sha256
        and report["tenant_id"] == grant.tenant
        and report["version"] == grant.version,
        "snapshot_scope",
    )
    for name, expected in sorted(report["artifacts"].items()):
        if not name.startswith("curated/"):
            continue
        path = snapshot / name
        require(
            path.resolve().is_relative_to((snapshot / "curated").resolve())
            and digest(path) == expected,
            "corrupt_partition",
        )
        for batch in pq.ParquetFile(path).iter_batches(
            columns=[
                "tenant_id",
                "sender_id",
                "intent_id",
                "event_time",
                "available_at",
                "amount_vnd",
            ]
        ):
            for row in batch.to_pylist():
                require(row["tenant_id"] == grant.tenant, "snapshot_scope")
                yield Attempt(**row)
