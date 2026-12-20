from .runtime import relay, consume, repair, publisher, reader, LEDGER
import subprocess
import socket
import secrets
from pathlib import Path
from uuid import uuid4
from contextlib import ExitStack
import time

import psycopg
from psycopg.types.json import Jsonb
from confluent_kafka.admin import AdminClient, NewTopic


def run(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def launch(stack, image, port, *env):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        local = s.getsockname()[1]
    addr = f"127.0.0.1:{local}"
    args = [item for value in env for item in ("-e", value.format(addr=addr))]
    container = run("run", "--rm", "-d", "-p", f"{addr}:{port}", *args, image)
    stack.callback(run, "rm", "-f", container)
    return addr


def verify(db, broker):
    migration = next(
        Path("services/core/src/main/resources/db/migration").glob("V4__*.sql")
    ).read_text()
    db.execute(
        "CREATE DOMAIN revision_number AS bigint; CREATE TABLE tenants(id uuid PRIMARY KEY);"
        + migration[
            migration.index("CREATE TABLE outbox") : migration.index(
                "CREATE TABLE processed_events"
            )
        ]
    )
    db.execute(Path(__file__).with_name("install.sql").read_text())
    tenant, account = uuid4(), uuid4()
    db.execute("INSERT INTO tenants VALUES(%s)", (tenant,))
    for seq in [2, 1]:
        db.execute(
            """INSERT INTO outbox(tenant_id,producer_source,aggregate_type,aggregate_id,aggregate_version,event_type,schema_version,partition_key,causation_id,correlation_id,trace_id,payload,occurred_at,available_at,published_at)
        VALUES(%s,'/sentinel/core','account',%s,%s,%s,1,%s,%s,%s,'trace',%s,now(),now(),CASE WHEN %s=1 THEN now() END)""",
            (
                tenant,
                account,
                seq,
                LEDGER,
                f'["{tenant}","{account}"]',
                uuid4(),
                uuid4(),
                Jsonb(
                    dict(
                        posting_id=str(uuid4()),
                        account_id=str(account),
                        account_posting_seq=seq,
                        net_delta_minor=seq * 10,
                        currency="VND",
                    )
                ),
                seq,
            ),
        )
    scope = "replay-qa"
    admin = AdminClient({"bootstrap.servers": broker})
    for future in admin.create_topics(
        [NewTopic(t, 2, 1) for t in [LEDGER, scope + "." + LEDGER]]
    ).values():
        future.result(timeout=45)
    p = publisher(broker)
    with db.transaction() as tx:
        assert relay(db, p) == 1
        raise_rollback = psycopg.Rollback(tx)
        raise raise_rollback
    assert relay(db, p) == 1
    assert relay(db, p) == 0

    def read(scope, count):
        c = reader(broker, [LEDGER], scope)
        try:
            for _ in range(count):
                assert consume(db, c, scope)
        finally:
            c.close()

    class InterruptedCheckpoint:
        def __init__(self, consumer):
            self.poll = consumer.poll

        def commit(self, *, message, asynchronous):
            assert not asynchronous
            assert db.execute("SELECT count(*) FROM stream.inbox").fetchone() == (1,)
            raise ConnectionError("interrupted before checkpoint")

    consumer = reader(broker, [LEDGER])
    try:
        try:
            consume(db, InterruptedCheckpoint(consumer))
        except ConnectionError as exc:
            assert str(exc) == "interrupted before checkpoint"
        else:
            raise AssertionError("checkpoint interruption was missed")
    finally:
        consumer.close()
    read("live", 1)

    def state():
        return db.execute(
            "SELECT scope,ready,net_minor FROM stream.accounts ORDER BY scope"
        ).fetchall()

    assert state() == [("live", False, None)]
    repair(db)
    assert state() == [("live", True, 30)]
    p.produce(LEDGER, b"malformed")
    import json

    event = db.execute("SELECT body FROM stream.inbox WHERE seq=2").fetchone()[0]
    encoded = json.dumps(event)
    ambiguous = encoded.replace(
        '"net_delta_minor": 20', '"net_delta_minor": 19, "net_delta_minor": 20'
    )
    assert ambiguous != encoded
    p.produce(LEDGER, ambiguous.encode(), key=f'["{tenant}","{account}"]')
    p.flush()
    read("live", 3)
    assert db.execute("SELECT count(*) FROM stream.dlq").fetchone() == (2,)
    try:
        relay(db, p, scope)
    except PermissionError:
        pass
    else:
        raise AssertionError("unauthorized replay")
    db.execute("INSERT INTO stream.replays VALUES(%s,current_user,%s)", (scope, tenant))
    db.execute(
        """UPDATE outbox SET available_at=now()+interval '1 day' WHERE aggregate_version=2"""
    )
    assert relay(db, p, scope) == 1
    read(scope, 1)
    assert state() == [("live", True, 30), (scope, True, 10)]
    db.execute("UPDATE outbox SET available_at=now() WHERE aggregate_version=2")
    assert relay(db, p, scope) == 2
    read(scope, 2)
    assert state() == [("live", True, 30), (scope, True, 30)]
    print(
        "PASS relay rollback after ack, pre-checkpoint interruption, restart, duplicate, ambiguous JSON quarantine, replay cutoff, gap park/backfill, redacted DLQ, replay denial and isolated projection"
    )


if __name__ == "__main__":
    with ExitStack() as stack:
        secret = secrets.token_hex()
        pg = launch(stack, "postgres:16.13-alpine", 5432, "POSTGRES_PASSWORD=" + secret)
        broker = launch(
            stack,
            "apache/kafka:3.9.1",
            9092,
            "KAFKA_ADVERTISED_LISTENERS=PLAINTEXT://{addr}",
            "KAFKA_NODE_ID=1",
            "KAFKA_PROCESS_ROLES=broker,controller",
            "KAFKA_LISTENERS=PLAINTEXT://:9092,CONTROLLER://:9093",
            "KAFKA_CONTROLLER_LISTENER_NAMES=CONTROLLER",
            "KAFKA_CONTROLLER_QUORUM_VOTERS=1@localhost:9093",
            "KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR=1",
            "KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS=0",
        )
        for attempt in range(60):
            try:
                db = stack.enter_context(
                    psycopg.connect(
                        f"postgresql://postgres:{secret}@{pg}/postgres", autocommit=True
                    )
                )
                break
            except psycopg.OperationalError:
                if attempt == 59:
                    raise
                time.sleep(1)
        verify(db, broker)
