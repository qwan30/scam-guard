import hashlib
import json
from pathlib import Path
from datetime import datetime

import psycopg
from confluent_kafka import Consumer, Producer
from jsonschema import Draft202012Validator, FormatChecker, ValidationError

EVENTS = Path(__file__).resolve().parents[2] / "contracts/events"
TOPICS = json.loads((EVENTS / "topics.json").read_text())
VALIDATORS = {
    topic: Draft202012Validator(
        json.loads((EVENTS / f"{topic}.schema.json").read_text()),
        format_checker=FormatChecker(),
    )
    for topic in TOPICS
}
LEDGER = "account.ledger.changed.v1"
SELECT = """SELECT to_jsonb(o)-ARRAY['partition_key','aggregate_type','published_at','created_at'], partition_key
 FROM outbox o """
LIVE = "live"


def publisher(broker):
    return Producer(
        {
            **(broker if isinstance(broker, dict) else {"bootstrap.servers": broker}),
            "enable.idempotence": True,
            "message.timeout.ms": 12000,
        }
    )


def reader(broker, topics, scope=LIVE, name="projection"):
    c = Consumer(
        {
            **(broker if isinstance(broker, dict) else {"bootstrap.servers": broker}),
            "group.id": scope + "." + name,
            "enable.auto.commit": False,
            "auto.offset.reset": "earliest",
        }
    )
    c.subscribe([channel(t, scope) for t in topics])
    return c


def channel(topic, scope):
    return topic if scope == LIVE else scope + "." + topic


def validate(e, key):
    if (
        not isinstance(e, dict)
        or not isinstance(e.get("event_type"), str)
        or e["event_type"] not in TOPICS
    ):
        raise ValueError("unknown topic")
    topic = e["event_type"]
    VALIDATORS[topic].validate(e)
    p = e["payload"]
    expected = [e[k] if k in e else p[k] for k in TOPICS[topic]["key"]]
    if json.dumps(expected, separators=(",", ":")).encode() != key:
        raise ValueError("partition")
    if topic == LEDGER and (
        p["account_id"] != e["aggregate_id"]
        or p["account_posting_seq"] != e["aggregate_version"]
    ):
        raise ValueError("sequence")
    if datetime.fromisoformat(e["occurred_at"]) > datetime.fromisoformat(
        e["available_at"]
    ):
        raise ValueError("timestamps")


def wire(e, key):
    for field in ("occurred_at", "available_at"):
        e[field] = e[field].replace("+00:00", "Z")
    validate(e, key.encode())
    return json.dumps(e, separators=(",", ":")).encode()


def allowed(db, scope):
    if scope == LIVE:
        return None
    row = db.execute(
        "SELECT tenant FROM stream.replays WHERE scope=%s AND operator=current_user",
        (scope,),
    ).fetchone()
    if not row:
        raise PermissionError("replay denied")
    return row[0]


def relay(db, producer, scope=LIVE, limit=128):
    with db.transaction():
        db.execute("SET LOCAL TIME ZONE 'UTC'")
        live = scope == LIVE
        where = (
            "WHERE published_at IS NULL AND available_at<=now()"
            if live
            else "WHERE tenant_id=%s AND available_at<=now()"
        )
        suffix = " LIMIT %s FOR UPDATE" if live else ""
        args = (limit,) if live else (allowed(db, scope),)
        rows = db.cursor(name="stream_batch") if not live else db.cursor()
        rows.execute(
            SELECT
            + where
            + " ORDER BY tenant_id,aggregate_id,aggregate_version,event_id"
            + suffix,
            args,
        )
        count = 0
        sent = []
        errors = []
        for e, key in rows:
            if e["event_type"] == "payments.intent.v1" and json.loads(key) == [
                e["tenant_id"],
                e["aggregate_id"],
            ]:
                key = json.dumps(
                    [e["tenant_id"], e["payload"]["payer_account_id"]],
                    separators=(",", ":"),
                )
            producer.produce(
                channel(e["event_type"], scope),
                value=wire(e, key),
                key=key,
                on_delivery=lambda err, msg: errors.append(err) if err else None,
            )
            if live:
                sent.append((e["tenant_id"], e["producer_source"], e["event_id"]))
            count += 1
            if count % limit == 0 and (producer.flush(15) or errors):
                raise ConnectionError("delivery not confirmed")
        if producer.flush(15) or errors:
            raise ConnectionError("delivery not confirmed")
        if live and sent:
            with db.cursor() as cur:
                cur.executemany(
                    "UPDATE outbox SET published_at=clock_timestamp() WHERE tenant_id=%s AND producer_source=%s AND event_id=%s",
                    sent,
                )
        return count


def save(db, e, scope, name):
    p = e["payload"]
    ledger = e["event_type"] == LEDGER
    identity = (scope, name, e["tenant_id"], e["producer_source"], e["event_id"])
    inserted = db.execute(
        """INSERT INTO stream.inbox VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
     ON CONFLICT(scope,consumer_name,tenant,source,event_id) DO NOTHING""",
        identity
        + (
            e["event_type"],
            e["aggregate_id"],
            e["aggregate_version"],
            p["posting_id"] if ledger else None,
            p["net_delta_minor"] if ledger else None,
            psycopg.types.json.Jsonb(e),
        ),
    )
    if not inserted.rowcount:
        old = db.execute(
            "SELECT body FROM stream.inbox WHERE scope=%s AND consumer_name=%s AND tenant=%s AND source=%s AND event_id=%s",
            identity,
        ).fetchone()
        if old[0] != e:
            raise ValueError("identity conflict")


def unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON field")
    return obj


def consume(db, c, scope=LIVE, name="projection", timeout=15):
    if (
        not db.autocommit
        or db.info.transaction_status != psycopg.pq.TransactionStatus.IDLE
    ):
        raise RuntimeError("consumer requires an idle autocommit connection")
    msg = c.poll(timeout)
    if msg is None:
        return False
    if msg.error():
        raise ConnectionError(str(msg.error()))
    with db.transaction():
        tenant = allowed(db, scope)
        body_hash = None
        try:
            with db.transaction():
                e = json.loads(
                    (msg.value() or b"").decode("utf-8"),
                    object_pairs_hook=unique_fields,
                )
                if (
                    isinstance(e, dict)
                    and e.get("event_type") == msg.topic()
                    and scope == LIVE
                ):
                    body_hash = event_hash(e)
                validate(e, msg.key())
                if channel(e["event_type"], scope) != msg.topic() or (
                    tenant and str(tenant) != e["tenant_id"]
                ):
                    raise ValueError("wrong route")
                save(db, e, scope, name)
        except (
            RecursionError,
            ValidationError,
            ValueError,
            KeyError,
            psycopg.errors.UniqueViolation,
        ) as exc:
            ref = hashlib.sha256(
                f"{msg.topic()}:{msg.partition()}:{msg.offset()}".encode()
            ).hexdigest()
            db.execute(
                "INSERT INTO stream.dlq(scope,consumer_name,ref,reason,body_hash) VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                (scope, name, ref, type(exc).__name__, body_hash),
            )
    committed = c.commit(message=msg, asynchronous=False)
    if not committed or any(part.error for part in committed):
        raise ConnectionError("offset commit not confirmed")
    return True


def repair(db, scope=LIVE, name="projection"):
    with db.transaction():
        db.execute("SET LOCAL TIME ZONE 'UTC'")
        tenant = allowed(db, scope)
        if scope == LIVE and not db.execute("SELECT stream.can_repair()").fetchone()[0]:
            return
        gaps = db.execute(
            "SELECT tenant,aggregate_id,high_water FROM stream.accounts WHERE scope=%s AND consumer_name=%s AND NOT ready",
            (scope, name),
        )
        for t, a, h in gaps:
            if tenant and t != str(tenant):
                raise PermissionError("tenant")
            for e, k in db.execute(
                SELECT
                + "WHERE tenant_id=%s AND aggregate_id=%s AND event_type=%s AND aggregate_version<=%s AND available_at<=now() ORDER BY aggregate_version",
                (t, a, LEDGER, h),
            ):
                wire(e, k)
                save(db, e, scope, name)


def redeliver(db, producer, limit=128):
    """Re-publish one bounded batch. The live consumer owns inbox writes."""
    with db.transaction():
        db.execute("SET LOCAL TIME ZONE 'UTC'")
        rows = db.execute(
            SELECT
            + """JOIN stream.missing_financial(%s) m
                ON m.source=o.producer_source AND m.missing_id=o.event_id
                WHERE o.tenant_id=current_setting('app.tenant_id')::uuid
                ORDER BY o.aggregate_id,o.aggregate_version,o.producer_source,o.event_id""",
            (limit,),
        ).fetchall()
        errors = []
        for event, key in rows:
            producer.produce(
                event["event_type"],
                value=wire(event, key),
                key=key,
                on_delivery=lambda err, msg: errors.append(err) if err else None,
            )
        if producer.flush(15) or errors:
            raise ConnectionError("recovery delivery not confirmed")
        return len(rows)


def event_hash(event):
    return hashlib.sha256(
        json.dumps(event, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def redrive(db, producer, approval):
    with db.transaction():
        db.execute("SET LOCAL TIME ZONE 'UTC'")
        row = db.execute(
            "SELECT * FROM stream.claim_redrive(%s)", (approval,)
        ).fetchone()
        if not row:
            return 0
        event, key, pin = row
        payload = wire(event, key)
        if event_hash(event) != pin:
            raise ValueError("quarantined envelope differs from published event")
        errors = []
        producer.produce(
            event["event_type"],
            value=payload,
            key=key,
            on_delivery=lambda err, msg: errors.append(err) if err else None,
        )
        if producer.flush(15) or errors:
            raise ConnectionError("redrive delivery not confirmed")
        return 1
