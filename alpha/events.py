"""Native event contracts and replay/compatibility model."""

import json
from copy import deepcopy

from jsonschema import Draft202012Validator, FormatChecker

from . import encoded, machine

STRING = {"type": "string", "pattern": "^[A-Za-z0-9_./:-]{1,160}$"}
INT = {"type": "integer", "minimum": 1, "maximum": 9007199254740991}
TIME = {"type": "string", "format": "date-time", "pattern": "Z$"}
FIELDS = dict.fromkeys(
    "event_id producer_source event_type tenant_id aggregate_id trace_id causation_id correlation_id".split(),
    STRING,
)
FIELDS.update(
    aggregate_version=INT,
    schema_version=INT,
    occurred_at=TIME,
    available_at=TIME,
    payload={"type": "object"},
)
MAP = dict(
    zip(
        FIELDS,
        "id source type tenantid subject traceid causationid correlationid aggregateversion dataschema time availableat data".split(),
        strict=True,
    )
)
SPECIAL = {
    "payments.posted": dict(
        payer_ref=STRING,
        recipient_ref=STRING,
        amount_minor=INT,
        currency={"const": "VND"},
        posting_id=STRING,
    ),
    "account.ledger.changed": dict(
        posting_id=STRING,
        account_id=STRING,
        account_posting_seq=INT,
        net_delta_minor=INT | {"minimum": -9007199254740991},
        currency={"const": "VND"},
    ),
    "risk.decision": dict(
        decision_id=STRING,
        decision_envelope_hash={"pattern": "^[0-9a-f]{64}$", "type": "string"},
        intent_id=STRING,
        intent_version=INT,
        policy_version={"type": ["string", "null"]},
        operational_status={
            "enum": ["OK", "DEGRADED", "RETRY_REQUIRED", "UNAVAILABLE"]
        },
        action={"enum": ["ALLOW", "WARN", "STEP_UP", "HOLD", "DENY", None]},
    ),
    "payments.intent": dict(
        payer_account_id=STRING,
        recipient_ref=STRING,
        amount_minor=INT,
        currency={"const": "VND"},
    ),
}
BASE_KEYS = dict(
    zip(
        "payments.intent payments.posted account.ledger.changed payments.status risk.decision evidence.submitted evidence.ready reports.status cases.status labels.verified risk.tag.changed models.activated".split(),
        "payer_account_id transfer_or_operation_id account_id intent_id intent_id evidence_id evidence_id report_id case_id entity_id entity_ref task".split(),
        strict=True,
    )
)


def manifest():
    topics = {r["event"] for r in machine.registry().values()} | {
        k + ".v1" for k in BASE_KEYS
    }
    topics.update(
        [
            "identity.corrected.v1",
            "authority.epoch.changed.v1",
            "labels.revoked.v1",
            "events.dlq.v1",
        ]
    )
    return {
        t: {
            "producer": "core" if "dlq" not in t else "relay",
            "consumers": consumers(t),
            "key": ["tenant_id", BASE_KEYS.get(t[:-3], "aggregate_id")],
            "ordering": "contiguous" if t.startswith("account.") else "snapshot_on_gap",
            "compatibility": "BACKWARD_TRANSITIVE + forward-safe optional",
            "schema_revision": 1,
            "replay": "isolated namespace, original identity, no live writes",
        }
        for t in sorted(topics)
    }


def consumers(t):
    if "dlq" in t:
        return ["operations"]
    if t.startswith(("payments.", "account.", "risk.")):
        return ["feature-builder", "projection", "audit"]
    if t.startswith("labels."):
        return ["offline-label-store"]
    if t.startswith("models."):
        return ["risk-api"]
    return ["intelligence-worker", "audit"]


def closed(fields):
    return {
        "type": "object",
        "required": list(fields),
        "properties": fields,
        "additionalProperties": False,
    }


def schema(topic=None):
    result = {"$schema": "https://json-schema.org/draft/2020-12/schema"} | closed(
        FIELDS.copy()
    )
    if topic:
        props = result["properties"]
        props["event_type"] = {"const": topic}
        props["schema_version"] = {"const": 1}
        fields = SPECIAL.get(topic[:-3], {"resource_ref": STRING, "status": STRING})
        key = BASE_KEYS.get(topic[:-3])
        props["payload"] = closed(fields | {key: STRING} if key else fields)
        if topic == "risk.decision.v1":
            props["payload"].update(
                {
                    "if": {
                        "properties": {
                            "operational_status": {"enum": ["OK", "DEGRADED"]}
                        }
                    },
                    "then": {"properties": {"action": {"type": "string"}}},
                    "else": {"properties": {"action": {"type": "null"}}},
                }
            )
    return result


def cloud(event):
    result = {MAP[key]: value for key, value in event.items()}
    result["dataschema"] = (
        f"urn:sentinel:{event['event_type']}:{event['schema_version']}"
    )
    return result | {"specversion": "1.0", "datacontenttype": "application/json"}


def native(event):
    result = {key: event[value] for key, value in MAP.items()}
    result["schema_version"] = int(result["schema_version"].split(":")[-1])
    if event != cloud(result):
        raise ValueError("CloudEvents metadata mismatch")
    return result


def fixture(topic):
    event = {k: "demo" for k in FIELDS}
    event.update(
        event_id="evt_1",
        producer_source="/sentinel/core",
        event_type=topic,
        tenant_id="tenant_a",
        aggregate_id="account_a",
        aggregate_version=1,
        schema_version=1,
        occurred_at="2026-12-01T08:00:00Z",
        available_at="2026-12-01T08:00:01Z",
    )
    payloads = {
        "account.ledger.changed.v1": dict(
            account_id="account_a",
            posting_id="post_1",
            account_posting_seq=1,
            net_delta_minor=-10,
            currency="VND",
        ),
        "payments.posted.v1": dict(
            posting_id="post_1",
            payer_ref="acct_a",
            recipient_ref="acct_b",
            amount_minor=10,
            currency="VND",
        ),
        "payments.intent.v1": dict(
            payer_account_id="acct_a",
            recipient_ref="acct_b",
            amount_minor=10,
            currency="VND",
        ),
        "risk.decision.v1": dict(
            decision_id="decision_a",
            decision_envelope_hash="a" * 64,
            intent_id="account_a",
            intent_version=1,
            policy_version=None,
            operational_status="UNAVAILABLE",
            action=None,
        ),
    }
    payload = payloads.get(topic, {"resource_ref": "account_a", "status": "UPDATED"})
    if key := BASE_KEYS.get(topic[:-3]):
        payload.setdefault(key, event["aggregate_id"])
    return event | {"payload": payload}


def partition(event, topic):
    values = [event[k] if k in event else event["payload"][k] for k in topic["key"]]
    return json.dumps(values, separators=(",", ":"), ensure_ascii=False).encode()


def project(stream, namespace="live", *, readers=None):
    readers = readers or {
        "account.ledger.changed.v1": schema("account.ledger.changed.v1")
    }
    seen, cursors, totals, parked, postings = {}, {}, {}, [], {}
    for e in stream:
        if e["event_type"] not in readers:
            raise ValueError("unknown event type")
        Draft202012Validator(
            readers[e["event_type"]], format_checker=FormatChecker()
        ).validate(e)
        p = e["payload"]
        key = (namespace, e["tenant_id"], e["aggregate_id"])
        eid = (namespace, e["tenant_id"], e["producer_source"], e["event_id"])
        seq = p["account_posting_seq"]
        if seq != e["aggregate_version"] or p["account_id"] != key[-1]:
            raise ValueError("invalid ledger identity")
        occurrence = (*key, p["posting_id"])
        if eid in seen and seen[eid] != e:
            raise ValueError("conflicting event identity")
        seen[eid] = e
        if occurrence in postings:
            if postings[occurrence] != p:
                raise ValueError("conflicting posting")
            continue
        if seq != cursors.get(key, 0) + 1:
            parked.append(eid)
            continue
        cursors[key] = seq
        totals[key] = totals.get(key, 0) + p["net_delta_minor"]
        postings[occurrence] = p
    return totals, parked


def compatible(old, new):
    return old["required"] == new["required"] and all(
        new["properties"].get(k) == v for k, v in old["properties"].items()
    )


def exercise():
    for topic, metadata in manifest().items():
        spec = schema(topic)
        Draft202012Validator.check_schema(spec)
        validator = Draft202012Validator(spec, format_checker=FormatChecker())
        e = fixture(topic)
        validator.validate(e)
        assert json.loads(partition(e, metadata))[0] == e["tenant_id"]
        assert native(cloud(e)) == e
        assert not validator.is_valid(
            e | {"payload": e["payload"] | {"raw_evidence": "forbidden"}}
        )
        assert not validator.is_valid(e | {"schema_version": 99})
        if topic == "risk.decision.v1":
            assert not validator.is_valid(
                e | {"payload": e["payload"] | {"action": "ALLOW"}}
            )
        old = spec["properties"]["payload"]
        new = deepcopy(old)
        new["properties"]["extra_ref"] = STRING
        assert compatible(old, new)
        assert Draft202012Validator(new).is_valid(e["payload"])
        upgraded = e["payload"] | {"extra_ref": "ref"}
        projected = {k: v for k, v in upgraded.items() if k in old["properties"]}
        assert Draft202012Validator(old).is_valid(projected)
        new["required"].append("extra_ref")
        assert not compatible(old, new)
    first = fixture("account.ledger.changed.v1")
    second = first | {
        "aggregate_version": 2,
        "event_id": "evt_2",
        "payload": first["payload"]
        | {"posting_id": "post_2", "account_posting_seq": 2},
    }
    stream = [second, first, first, second]
    totals, parked = project(stream)
    assert list(totals.values()) == [-20] and len(parked) == 1
    assert set(project(stream, "replay")[0]).isdisjoint(totals)
    # Dual-published versions have distinct transport identities for one posting.
    v2 = first | {
        "event_type": "account.ledger.changed.v2",
        "schema_version": 2,
        "event_id": "evt_1_v2",
    }
    readers = {
        first["event_type"]: schema(first["event_type"]),
        v2["event_type"]: schema(v2["event_type"]),
    }
    readers[v2["event_type"]]["properties"]["schema_version"] = {"const": 2}
    for pair in ([first, v2], [v2, first]):
        assert project(pair, readers=readers) == project([first])


def outputs():
    topics = manifest()
    return {
        "contracts/events/envelope.schema.json": encoded(schema()),
        "contracts/events/topics.json": encoded(topics),
        "contracts/fixtures/events.json": encoded([fixture(t) for t in topics]),
        "contracts/events/cloud-mapping.json": encoded(MAP),
        **{
            "contracts/events/" + t + ".schema.json": encoded(schema(t)) for t in topics
        },
    }
