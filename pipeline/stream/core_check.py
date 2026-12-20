import time
import json
import os
import subprocess
import shutil
import secrets
import sys
from pathlib import Path
from contextlib import ExitStack

import psycopg
from confluent_kafka import KafkaError
from confluent_kafka.admin import (
    AdminClient,
    NewTopic,
    AclBinding,
    AclOperation,
    AclPermissionType,
    ResourceType,
    ResourcePatternType,
)
from .check import launch
from .runtime import relay, reader, publisher, consume, channel, repair

sys.path.insert(0, str(Path("tests/wallet").resolve()))
from run import create, send, check, sandbox, T, PAYER  # noqa: E402

REPLAY = "replay-qa"


def kafka(stack, topics):
    passwords = {
        u: secrets.token_hex() for u in ("admin", "sender", "viewer", "replayer")
    }
    users = " ".join(f'user_{k}="{v}"' for k, v in passwords.items())
    addr = launch(
        stack,
        "apache/kafka:3.9.1",
        9092,
        "KAFKA_ADVERTISED_LISTENERS=EXTERNAL://{addr},INTERNAL://localhost:9094",
        "KAFKA_NODE_ID=1",
        "KAFKA_PROCESS_ROLES=broker,controller",
        "KAFKA_LISTENERS=EXTERNAL://:9092,CONTROLLER://localhost:9093,INTERNAL://localhost:9094",
        "KAFKA_LISTENER_SECURITY_PROTOCOL_MAP=EXTERNAL:SASL_PLAINTEXT,INTERNAL:PLAINTEXT,CONTROLLER:PLAINTEXT",
        "KAFKA_INTER_BROKER_LISTENER_NAME=INTERNAL",
        "KAFKA_CONTROLLER_LISTENER_NAMES=CONTROLLER",
        "KAFKA_CONTROLLER_QUORUM_VOTERS=1@localhost:9093",
        "KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR=1",
        "KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS=0",
        "KAFKA_AUTHORIZER_CLASS_NAME=org.apache.kafka.metadata.authorizer.StandardAuthorizer",
        "KAFKA_SUPER_USERS=User:ANONYMOUS;User:admin",
        "KAFKA_SASL_ENABLED_MECHANISMS=PLAIN",
        "KAFKA_AUTO_CREATE_TOPICS_ENABLE=false",
        "KAFKA_LISTENER_NAME_EXTERNAL_PLAIN_SASL_JAAS_CONFIG=org.apache.kafka.common.security.plain.PlainLoginModule required "
        + users
        + ";",
    )
    configs = {
        u: {
            "bootstrap.servers": addr,
            "security.protocol": "SASL_PLAINTEXT",
            "sasl.mechanism": "PLAIN",
            "sasl.username": u,
            "sasl.password": v,
            "log_level": 2,
        }
        for u, v in passwords.items()
    }
    admin = AdminClient(configs["admin"])
    acls = []

    def grant(user, resource, name, op):
        acls.append(
            AclBinding(
                resource,
                name,
                ResourcePatternType.LITERAL,
                "User:" + user,
                "*",
                op,
                AclPermissionType.ALLOW,
            )
        )

    streams = []
    for scope, user, worker in [
        ("live", "sender", "viewer"),
        (REPLAY, "replayer", "replayer"),
    ]:
        grant(worker, ResourceType.GROUP, scope + ".projection", AclOperation.READ)
        grant(user, ResourceType.BROKER, "kafka-cluster", AclOperation.IDEMPOTENT_WRITE)
        for topic in topics:
            name = channel(topic, scope)
            streams.append(NewTopic(name, 2, 1))
            grant(user, ResourceType.TOPIC, name, AclOperation.WRITE)
            grant(worker, ResourceType.TOPIC, name, AclOperation.READ)
    for future in admin.create_topics(streams).values():
        future.result(50)
    for future in admin.create_acls(acls).values():
        future.result(20)

    for _ in range(30):
        if {channel(t, REPLAY) for t in topics} <= set(
            AdminClient(configs["replayer"]).list_topics(timeout=5).topics
        ) and all(
            set(topics) <= set(AdminClient(configs[user]).list_topics(timeout=5).topics)
            for user in ("sender", "viewer")
        ):
            break
        time.sleep(0.25)
    else:
        raise RuntimeError("ACL propagation failed")
    return configs


def provision(stack, w):
    w.sql(
        "BEGIN;"
        + "".join(
            Path(__file__).with_name(name).read_text()
            for name in ("install.sql", "security.sql")
        )
        + "COMMIT;"
    )
    dbs = {}
    for role, scope, group in [
        ("sender", "live", "sentinel_relay"),
        ("viewer", "live", "sentinel_replay"),
        ("replayer", REPLAY, "sentinel_replay"),
    ]:
        password = secrets.token_hex()
        w.sql(f"""CREATE ROLE {role} LOGIN PASSWORD '{password}' IN ROLE {group};
          ALTER ROLE {role} SET app.tenant_id='{T}';
          INSERT INTO stream.principals VALUES('{role}','{T}','{scope}',{str(role != "sender").lower()});""")
        if role == "replayer":
            w.sql(f"INSERT INTO stream.replays VALUES('{scope}','{role}','{T}');")
        dbs[role] = stack.enter_context(
            psycopg.connect(
                w.env["WALLET_DATABASE_URL"][5:],
                user=role,
                password=password,
                autocommit=True,
            )
        )
    return dbs


def verify(stack, w):
    assert check(send(w, create(w)), 200)["state"] == "POSTED"
    dbs = provision(stack, w)
    replay = dbs["replayer"]
    password = secrets.token_hex(32)
    w.sql(
        f"""CREATE ROLE "sg_reconcile_{T}" LOGIN PASSWORD '{password}' IN ROLE sentinel_reconcile"""
    )
    env = os.environ | dict(
        RECONCILE_URL=w.env["WALLET_DATABASE_URL"][5:],
        RECONCILE_TENANT=T,
        RECONCILE_PASSWORD=password,
    )
    env.pop("RECONCILE_SCOPE", None)

    def report(expected, make=False):
        command = [sys.executable, "-m", "pipeline.reconcile"]
        if make:
            command = [shutil.which("make") or "mingw32-make", "-s", "reconcile"]
        p = subprocess.run(
            command,
            env=env | {"PYTHON": '"' + sys.executable + '"'},
            capture_output=True,
        )
        assert p.returncode == expected, (p.returncode, p.stdout, p.stderr)
        totals = json.loads(p.stdout)
        assert totals["scope"] == "core_and_live_projection"
        return totals

    before = report(1)
    assert before["errors"]["unpublished"] == before["errors"]["missing_inbox"] == 6
    assert before["errors"]["projection_mismatch"] == 3
    topics = w.sql(
        f"SELECT DISTINCT event_type FROM outbox WHERE tenant_id='{T}'"
    ).splitlines()
    configs = kafka(stack, topics)
    count = int(w.sql(f"SELECT count(*) FROM outbox WHERE tenant_id='{T}'"))
    for scope, user, worker in [
        ("live", "sender", "viewer"),
        (REPLAY, "replayer", "replayer"),
    ]:
        assert relay(dbs[user], publisher(configs[user]), scope) == count
        c = reader(configs[worker], topics, scope)
        db = dbs[worker]
        try:
            for _ in range(count):
                assert consume(db, c, scope)
        finally:
            c.close()
        repair(db, scope)
        assert db.execute("SELECT count(*) FROM stream.inbox").fetchone() == (count,)
        assert db.execute(
            "SELECT net_minor FROM stream.accounts WHERE ready AND aggregate_id=%s",
            (PAYER,),
        ).fetchone() == (9995000,)
        assert db.execute("SELECT count(*) FROM stream.dlq").fetchone() == (0,)
    good = report(0, make=True)
    assert good["live"] == {"expected": 6, "observed": 6}
    print("PASS make reconcile live and Core", good)
    where = f"tenant='{T}' AND scope='live' AND consumer_name='projection' AND aggregate_id='{PAYER}' AND seq=2 AND topic='account.ledger.changed.v1'"
    w.sql(f"UPDATE stream.inbox SET delta=delta+1 WHERE {where}")
    changed = report(1)["errors"]
    assert (
        changed["missing_inbox"]
        == changed["extra_inbox"]
        == changed["projection_mismatch"]
        == 1
    )
    w.sql(f"UPDATE stream.inbox SET delta=delta-1,body=body-'payload' WHERE {where}")
    altered = report(1)["errors"]
    assert (
        altered["missing_inbox"] == altered["extra_inbox"] == 1
        and altered["projection_mismatch"] == 0
    )
    w.sql(f"DELETE FROM stream.inbox WHERE {where}")
    missing = report(1)["errors"]
    assert (
        missing["missing_inbox"] == missing["projection_mismatch"] == 1
        and missing["extra_inbox"] == 0
    )
    assert replay.execute(
        "SELECT count(*) FROM stream.inbox WHERE seq=2 AND aggregate_id=%s", (PAYER,)
    ).fetchone() == (1,)
    print(
        "PASS unpublished backlog, wrong movement, changed envelope and missing live row despite replay"
    )
    foreign = "00000000-0000-4000-8000-000000000002"
    assert int(w.sql(f"SELECT count(*) FROM outbox WHERE tenant_id='{foreign}'")) > 0
    for db in dbs.values():
        db.execute("SELECT set_config('app.tenant_id',%s,false)", (foreign,))
        assert not db.execute("SELECT 1 FROM outbox").fetchone()
    assert replay.execute("SELECT DISTINCT scope FROM stream.accounts").fetchall() == [
        (REPLAY,)
    ]
    for sql in [
        "UPDATE outbox SET published_at=now()",
        "INSERT INTO stream.inbox SELECT 'live',consumer_name,tenant,source,event_id,topic,aggregate_id,seq,posting,delta,body FROM stream.inbox",
        "DELETE FROM ledger_entries",
    ]:
        try:
            replay.execute(sql)
        except psycopg.errors.InsufficientPrivilege:
            continue
        raise AssertionError(sql)
    errors = []
    p = publisher(configs["replayer"])
    p.produce(
        topics[0],
        b"denied",
        on_delivery=lambda err, msg: errors.append(err.code() if err else None),
    )
    assert p.flush(15) == 0 and errors == [KafkaError.TOPIC_AUTHORIZATION_FAILED], (
        errors
    )
    print(
        "PASS Core HTTP, full migrations, ledger parity, tenant isolation, replay ACL denial",
        count,
        topics,
    )


if __name__ == "__main__":
    with ExitStack() as stack:
        verify(stack, stack.enter_context(sandbox()))
