import time
import json
import os
import subprocess
import shutil
import secrets
from tempfile import TemporaryDirectory
from uuid import uuid4
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pipeline.provider import DOMAIN
from pipeline.reconcile import record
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
from . import reconciliation_check
from .runtime import (
    redrive,
    relay,
    reader,
    publisher,
    consume,
    channel,
    repair,
    redeliver,
)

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

    for name in reconciliation_check.CONSUMERS:
        grant("viewer", ResourceType.GROUP, "live." + name, AclOperation.READ)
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


def exception_drill(w, env, password, rid, *, rebuild=False, compensate=False):
    from sandbox import U
    from hashlib import sha256

    analyst, reviewer = str(uuid4()), str(uuid4())
    for actor, role in [(analyst, "ANALYST"), (reviewer, "REVIEWER")]:
        w.sql(f"""INSERT INTO users(tenant_id,id,external_subject,status) VALUES ('{T}','{actor}','{actor}','ACTIVE');
          INSERT INTO wallet_sessions(tenant_id,id,user_id,expires_at) VALUES ('{T}','{actor}','{actor}',now()+interval '1 hour');
          INSERT INTO role_grants(tenant_id,id,user_id,role,scope,granted_at)
          VALUES ('{T}',gen_random_uuid(),'{actor}','{role}','RECONCILIATION',now())""")
    w.sql(f"""INSERT INTO role_grants(tenant_id,id,user_id,role,scope,granted_at)
          VALUES ('{T}',gen_random_uuid(),'{analyst}','REVIEWER','RECONCILIATION',now()),
                 ('{T}',gen_random_uuid(),'{U}','REVIEWER','RECONCILIATION',now()) ON CONFLICT DO NOTHING""")
    eid = w.sql(
        f"SELECT id FROM reconciliation_exceptions WHERE tenant_id='{T}' AND run_id='{rid}'"
    )
    with psycopg.connect(
        env["RECONCILE_URL"],
        user=f"sg_observer_{T}",
        password=password,
        autocommit=True,
    ) as db:

        def investigate(a, b, command_key=None):
            return db.execute(
                "SELECT investigate_exception(%s,%s,1,%s,%s,%s)",
                (T, eid, a, b, command_key or str(uuid4())),
            ).fetchone()[0]

        def packet():
            return db.execute("SELECT exception_packet(%s,%s)", (T, eid)).fetchone()[0]

        assert investigate(analyst, analyst) == "FORBIDDEN"
        assert investigate(U, reviewer) == "FORBIDDEN"
        assignment_key = str(uuid4())
        assert investigate(analyst, reviewer, "bad") == "IDEMPOTENCY_KEY_REQUIRED"
        assert investigate(analyst, reviewer, assignment_key) == "OK"
        assert investigate(analyst, reviewer, assignment_key) == "OK"
        assert investigate(analyst, U, assignment_key) == "IDEMPOTENCY_CONFLICT"
        assert investigate(analyst, reviewer) == "VERSION_CONFLICT"
        assert packet()["state"] == "INVESTIGATING"
        base = "/admin/reconciliation/exceptions/" + eid
        difference = "FAILED" if compensate else "BALANCES" if rebuild else "UNKNOWN"
        proposal = dict(
            resolution_code="COMPENSATE"
            if compensate
            else "REBUILD_BALANCES"
            if rebuild
            else "VERIFY_PROVIDER",
            evidence_refs=[rid],
        )

        def send_action(user, action, body, version, key=None):
            return w.call(
                base + "/" + action,
                body,
                token=w.token(user=user),
                tag=f'"{version}"',
                key=key or str(uuid4()),
            )

        assert send_action(reviewer, "proposals", proposal, 2).status_code == 403
        assert send_action(analyst, "proposals", proposal, 1).status_code == 412
        assert (
            send_action(
                analyst, "proposals", proposal | {"evidence_refs": [str(uuid4())]}, 2
            ).status_code
            == 409
        )
        key = str(uuid4())
        proposed = send_action(analyst, "proposals", proposal, 2, key)
        assert proposed.status_code == 200, proposed.text
        assert proposed.json() == dict(
            id=eid, status="RESOLUTION_PROPOSED", version=3, difference_type=difference
        )
        item = packet()
        canonical = json.dumps(
            [T, eid, 3, rid, item["source_digest"], analyst, proposal],
            sort_keys=True,
            separators=(",", ":"),
        )
        pin = sha256(canonical.encode()).hexdigest()
        assert pin == item["sha256"] and item["proposal"] == proposal
        approval = dict(
            sha256=pin,
            reason_code="APPROVE_COMPENSATION" if compensate else "RECHECK_REQUIRED",
        )
        for user in (U, analyst):
            assert send_action(user, "approvals", approval, 3).status_code == 403
        assert (
            send_action(
                reviewer, "approvals", approval | {"sha256": "0" * 64}, 3
            ).status_code
            == 409
        )
        approval_key = str(uuid4())
        approved = send_action(reviewer, "approvals", approval, 3, approval_key)
        assert approved.status_code == 200, approved.text
        assert approved.json() == dict(
            id=eid, status="APPROVED", version=4, difference_type=difference
        )
        assert (
            send_action(analyst, "proposals", proposal, 2, key).json()
            == proposed.json()
        )
        assert (
            send_action(reviewer, "approvals", approval, 3, approval_key).headers[
                "Idempotency-Replayed"
            ]
            == "true"
        )
        if rebuild or compensate:
            return eid
        w.sql(
            f"UPDATE role_grants SET revoked_at=now() WHERE tenant_id='{T}' AND user_id='{reviewer}'"
        )
        assert (
            send_action(reviewer, "approvals", approval, 3, approval_key).status_code
            == 403
        )
        assert packet()["state"] == "APPROVED"
        assert investigate(analyst, reviewer, assignment_key) == "FORBIDDEN"
        assert (
            w.sql(f"SELECT count(*) FROM audit_log WHERE resource_ref='{eid}'") == "4"
        )
        assert (
            w.sql(
                f"SELECT string_agg(payload->>'status',',' ORDER BY aggregate_version) FROM outbox WHERE aggregate_id='{eid}'"
            )
            == "OPEN,INVESTIGATING,RESOLUTION_PROPOSED,APPROVED"
        )
        assert (
            w.sql(
                f"SELECT count(*) FROM ledger_postings WHERE tenant_id='{T}' AND posting_type='PAYMENT'"
            )
            == "1"
        )
        print(
            "PASS assigned investigation, exact evidence and digest, distinct approval, revoked replay, UNKNOWN remains unclosed, four audited events and no repost"
        )


def provider_drill(w, env, receipt, deliver):
    observer_password = secrets.token_hex(32)
    w.sql(
        f"""CREATE ROLE "sg_observer_{T}" LOGIN PASSWORD '{observer_password}' IN ROLE sentinel_observer"""
    )
    key = Ed25519PrivateKey.generate()
    entry = dict(
        reference=receipt["receipt_id"],
        transfer_id=receipt["transfer_id"],
        amount_minor=receipt["amount_minor"],
        currency=receipt["currency"],
        status="SETTLED",
    )
    watermark = w.sql("SELECT to_json(clock_timestamp())#>>'{}'")
    with TemporaryDirectory() as folder:
        path = Path(folder) / "statement.json"
        config = env | dict(
            RECONCILE_SCOPE="integrated",
            RECONCILE_STATEMENT=str(path),
            RECONCILE_PUBLIC_KEY=key.public_key().public_bytes_raw().hex(),
        )

        def query(rows, code, *, tamper=False, **changes):
            run = uuid4()
            config.update(
                RECONCILE_RUN_ID=str(run), RECONCILE_OBSERVER_PASSWORD=observer_password
            )
            raw = json.dumps(
                dict(tenant=T, watermark=watermark, records=rows, complete=True)
                | changes
            ).encode()
            path.write_bytes(raw + (b" " if tamper else b""))
            path.with_suffix(".sig").write_bytes(key.sign(DOMAIN + raw))
            proc = subprocess.run(
                [sys.executable, "-m", "pipeline.reconcile"],
                env=config,
                capture_output=True,
            )
            assert proc.returncode == code, (proc.returncode, proc.stdout, proc.stderr)
            if code == 2:
                assert not proc.stdout
                return
            report = json.loads(proc.stdout)
            assert report["scope"] == "core_and_live_projection_and_provider"
            observation = report.pop("observation")
            assert observation["id"] == str(run)
            if report["provider"]["issues"] == {"UNKNOWN": 1}:
                retry = subprocess.run(
                    [sys.executable, "-m", "pipeline.reconcile"],
                    env=config,
                    capture_output=True,
                )
                assert retry.returncode == 1
                recovered = json.loads(retry.stdout)
                assert recovered.pop("observation") == observation | {"replayed": True}
                assert recovered == report
                other = raw.replace(b"UNKNOWN", b"SETTLED")
                path.write_bytes(other)
                path.with_suffix(".sig").write_bytes(key.sign(DOMAIN + other))
                conflict = subprocess.run(
                    [sys.executable, "-m", "pipeline.reconcile"],
                    env=config,
                    capture_output=True,
                )
                assert conflict.returncode == 2 and not conflict.stdout
                print(
                    "PASS fresh CLI recovers original observation and rejects changed signed statement"
                )
                url = env["RECONCILE_URL"]
                assert (
                    record(url, T, observer_password, run, report)
                    == observation["digest"]
                )
                try:
                    record(url, T, observer_password, run, report | {"accounts": 99})
                except psycopg.errors.RaiseException as error:
                    assert "RUN_CONFLICT" in str(error)
                else:
                    raise AssertionError("run overwrite")
            return report["provider"]

        assert query([entry | dict(status="UNKNOWN")], 1)["issues"] == {"UNKNOWN": 1}
        assert query([], 1)["issues"] == {"NOT_FOUND": 1}
        assert query([entry | dict(status="FAILED")], 1)["issues"] == {"FAILED": 1}
        assert query([entry | dict(amount_minor=1)], 1)["issues"] == {
            "DETAIL_MISMATCH": 1
        }
        assert query(
            [entry, entry | dict(reference=str(uuid4()), transfer_id=str(uuid4()))], 1
        )["issues"] == {"PROVIDER_ONLY": 1}
        query([entry, entry], 2)
        query([entry], 2, tamper=True)
        query([entry], 2, tenant=str(uuid4()))
        query([entry], 2, complete=False)
        query([entry], 2, watermark="2020-01-01T00:00:00Z")
        assert query([entry], 0)["matched"] == 1
        assert (
            w.sql(f"SELECT count(*) FROM reconciliation_runs WHERE tenant_id='{T}'")
            == "6"
        )
        assert (
            w.sql(
                f"SELECT count(*) FROM reconciliation_exceptions WHERE tenant_id='{T}' AND state='OPEN'"
            )
            == "5"
        )
        assert (
            w.sql(
                f"SELECT count(*) FROM reconciliation_exceptions WHERE tenant_id='{T}' AND difference_type='UNKNOWN' AND provider_reference='{receipt['receipt_id']}'"
            )
            == "1"
        )
        print(
            "PASS six durable observations, five open exceptions, unknown preserved after settlement, replay and conflict"
        )
        assert (
            w.sql(
                f"SELECT count(*) FROM ledger_postings WHERE tenant_id='{T}' AND posting_type='PAYMENT'"
            )
            == "1"
        )
        print(
            "PASS signed mock provider reference lookup, unknown, missing, failed, mismatch, extra, duplicate, tamper, scope, incomplete, stale and settled without repost"
        )

        from sandbox import U
        from concurrent.futures import ThreadPoolExecutor

        config.pop("RECONCILE_RUN_ID")
        config["RECONCILE_SOURCE_REF"] = str(uuid4())
        raw = json.dumps(
            dict(
                tenant=T,
                watermark=watermark,
                records=[entry | {"status": "UNKNOWN"}],
                complete=True,
            )
        ).encode()
        path.write_bytes(raw)
        path.with_suffix(".sig").write_bytes(key.sign(DOMAIN + raw))
        command = [sys.executable, "-m", "pipeline.reconcile"]
        staged = subprocess.run(command, env=config, capture_output=True)
        assert staged.returncode == 1, staged.stderr
        request = json.loads(staged.stdout)["source"]
        digest = request.pop("digest")
        route = "/admin/reconciliation/runs"
        idem = str(uuid4())
        assert w.call(route, request, key=idem).status_code == 403
        w.sql(f"""INSERT INTO role_grants(tenant_id,id,user_id,role,scope,granted_at)
            VALUES ('{T}',gen_random_uuid(),'{U}','ADMIN','RECONCILIATION',now())""")
        assert (
            w.call(
                route, request | {"as_of": "2020-01-01T00:00:00Z"}, key=str(uuid4())
            ).status_code
            == 409
        )
        response = w.call(route, request, key=idem)
        assert response.status_code == 202, response.text
        job = response.json()
        rid = job["id"]
        assert job == dict(id=rid, status="QUEUED", version=1)
        assert w.call(route + "/" + rid).json()["status"] == "QUEUED"
        assert w.call(route, request, key=str(uuid4())).status_code == 409
        assert (
            w.call(route, request | {"source_ref": str(uuid4())}, key=idem).status_code
            == 409
        )
        worker = env | dict(
            RECONCILE_WORKER="once", RECONCILE_OBSERVER_PASSWORD=observer_password
        )
        worker.pop("RECONCILE_PASSWORD")

        def process(_):
            proc = subprocess.run(command, env=worker, capture_output=True)
            assert proc.returncode == 0, proc.stderr
            return json.loads(proc.stdout)

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(process, range(2)))
        assert (
            None in results and dict(id=rid, status="COMPLETED", version=3) in results
        ), results
        detail = w.call(route + "/" + rid).json()
        assert detail["status"] == "COMPLETED" and detail["exception_count"] == 1
        exception_drill(w, env, observer_password, rid)
        replay = w.call(route, request, key=idem)
        assert replay.json() == job and replay.headers["Idempotency-Replayed"] == "true"
        assert (
            w.sql(
                f"SELECT source_watermarks->>'source_digest' FROM reconciliation_runs WHERE id='{rid}'"
            )
            == digest
        )
        assert (
            w.sql(
                f"SELECT string_agg(payload->>'status',',' ORDER BY aggregate_version) FROM outbox WHERE aggregate_id='{rid}'"
            )
            == "QUEUED,RUNNING,COMPLETED"
        )
        assert (
            w.sql(f"SELECT count(*) FROM audit_log WHERE resource_ref='{rid}'") == "3"
        )
        assert (
            w.sql(
                f"SELECT count(*) FROM ledger_postings WHERE tenant_id='{T}' AND posting_type='PAYMENT'"
            )
            == "1"
        )
        print(
            "PASS staged signed snapshot, cutoff conflict, authorized enqueue, replay, concurrent workers, exception, audit and outbox without repost"
        )

        config["RECONCILE_SOURCE_REF"] = str(uuid4())
        staged = subprocess.run(command, env=config, capture_output=True)
        assert staged.returncode == 1
        second = json.loads(staged.stdout)["source"]
        second.pop("digest")
        queued = w.call(route, second, key=str(uuid4()))
        assert queued.status_code == 202
        broken = queued.json()["id"]
        with psycopg.connect(
            env["RECONCILE_URL"], user=f"sg_observer_{T}", password=observer_password
        ) as conn:
            trial = conn.execute("SELECT process_reconciliation(%s)", (T,)).fetchone()[
                0
            ]
            assert trial["id"] == broken and trial["status"] == "COMPLETED"
            conn.rollback()
        assert w.call(route + "/" + broken).json()["status"] == "QUEUED"
        w.sql(
            f"UPDATE reconciliation_sources SET report='{{}}' WHERE run_id='{broken}'"
        )
        failed = subprocess.run(command, env=worker, capture_output=True)
        assert failed.returncode == 1 and json.loads(failed.stdout) == dict(
            id=broken, status="FAILED", version=3
        )
        detail = w.call(route + "/" + broken).json()
        assert detail["status"] == "FAILED" and detail["exception_count"] == 0
        assert (
            w.sql(f"SELECT count(*) FROM outbox WHERE aggregate_id='{broken}'") == "3"
        )
        assert (
            w.sql(f"SELECT count(*) FROM audit_log WHERE resource_ref='{broken}'")
            == "3"
        )
        print(
            "PASS worker rollback restores queue, corrupted source fails without partial exceptions or duplicate events"
        )

        eid = w.sql(f"SELECT id FROM reconciliation_exceptions WHERE run_id='{rid}'")
        with psycopg.connect(
            env["RECONCILE_URL"],
            user=f"sg_observer_{T}",
            password=observer_password,
            autocommit=True,
        ) as db:

            def resolve(e, version, action, run, cmd=None):
                return db.execute(
                    "SELECT resolve_exception(%s,%s,%s,%s,%s,%s)",
                    (T, e, version, action, run, cmd or str(uuid4())),
                ).fetchone()[0]

            def stage_proof(row, ref, stamp, expected, *, token=None):
                raw = json.dumps(
                    dict(tenant=T, watermark=stamp, records=[row], complete=True)
                ).encode()
                path.write_bytes(raw)
                path.with_suffix(".sig").write_bytes(key.sign(DOMAIN + raw))
                config.update(
                    RECONCILE_SOURCE_REF=str(uuid4()), RECONCILE_SETTLEMENT_REF=ref
                )
                proc = subprocess.run(command, env=config, capture_output=True)
                assert proc.returncode == expected, proc.stderr
                source = json.loads(proc.stdout)["source"]
                source.pop("digest")
                job = w.call(route, source, key=str(uuid4()), token=token)
                assert job.status_code == 202, job.text
                run = job.json()["id"]
                assert process(None) == dict(id=run, status="COMPLETED", version=3)
                return run

            def now():
                return w.sql("SELECT to_json(clock_timestamp())#>>'{}'")

            validate = "validate_reconciled"
            assert resolve(eid, 4, validate, rid) == "STATE_CONFLICT"
            old = stage_proof(entry, entry["reference"], watermark, 0)
            assert resolve(eid, 4, validate, old) == "STATE_CONFLICT"
            wrong = stage_proof(entry, str(uuid4()), now(), 0)
            assert resolve(eid, 4, validate, wrong) == "STATE_CONFLICT"
            earlier = now()
            later = now()
            unknown = stage_proof(
                entry | {"status": "UNKNOWN"}, entry["reference"], later, 1
            )
            assert resolve(eid, 4, validate, unknown) == "STATE_CONFLICT"
            second = w.sql(
                f"SELECT id FROM reconciliation_exceptions WHERE run_id='{unknown}'"
            )
            escalation = str(uuid4())
            for _ in range(2):
                assert resolve(second, 1, "escalate", unknown, escalation) == "OK"
            assert (
                w.sql(
                    f"SELECT state FROM reconciliation_exceptions WHERE id='{second}'"
                )
                == "UNRESOLVED"
            )
            superseded = stage_proof(entry, entry["reference"], earlier, 0)
            assert resolve(eid, 4, validate, superseded) == "STATE_CONFLICT"
            ambiguous = stage_proof(entry, entry["reference"], later, 0)
            assert resolve(eid, 4, validate, ambiguous) == "STATE_CONFLICT"
            clear = stage_proof(entry, entry["reference"], now(), 0)
            with db.transaction():
                db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
                db.execute("SELECT pg_current_snapshot()")
                stage_proof(entry | {"status": "UNKNOWN"}, entry["reference"], now(), 1)
                assert resolve(eid, 4, validate, clear) == "STATE_CONFLICT"
            assert resolve(eid, 4, validate, clear) == "STATE_CONFLICT"
            clear = stage_proof(entry, entry["reference"], now(), 0)
            print(
                "PASS stale observer snapshot and superseded provider proof denied across independent connections"
            )
            assert resolve(second, 2, validate, clear) == "STATE_CONFLICT"
            assert resolve(eid, 3, validate, clear) == "VERSION_CONFLICT"
            where = f"tenant_id='{T}' AND account_id='{PAYER}'"
            w.sql(
                f"UPDATE account_balance_snapshots SET materialized_balance_minor=materialized_balance_minor+1 WHERE {where}"
            )
            try:
                assert resolve(eid, 4, validate, clear) == "STATE_CONFLICT"
            finally:
                w.sql(
                    f"UPDATE account_balance_snapshots SET materialized_balance_minor=materialized_balance_minor-1 WHERE {where}"
                )
            key_id = str(uuid4())
            for _ in range(2):
                assert resolve(eid, 4, validate, clear, key_id) == "OK"
            assert resolve(eid, 4, validate, old, key_id) == "IDEMPOTENCY_CONFLICT"
            assert resolve(eid, 5, "escalate", rid) == "STATE_CONFLICT"
            assert (
                w.sql(f"SELECT state FROM reconciliation_exceptions WHERE id='{eid}'")
                == "RECONCILED"
            )
            assert (
                w.sql(f"SELECT count(*) FROM audit_log WHERE resource_ref='{eid}'")
                == "5"
            )
            assert (
                w.sql(f"SELECT count(*) FROM outbox WHERE aggregate_id='{eid}'") == "5"
            )
            assert (
                w.sql(
                    f"SELECT count(*) FROM ledger_postings WHERE tenant_id='{T}' AND posting_type='PAYMENT'"
                )
                == "1"
            )
            print(
                "PASS escalation and settlement replay, stale watermark, wrong reference, UNKNOWN and missing approval denied, fresh balanced proof closes without repost"
            )

            def repair(exception, command):
                return db.execute(
                    "SELECT rebuild_balances(%s,%s,4,%s)", (T, exception, command)
                ).fetchone()[0]

            original = w.sql(
                f"SELECT materialized_balance_minor FROM account_balance_snapshots WHERE {where}"
            )
            w.sql(f"DELETE FROM account_balance_snapshots WHERE {where}")
            damaged = stage_proof(entry, entry["reference"], now(), 1)
            bad = w.sql(
                f"SELECT id FROM reconciliation_exceptions WHERE run_id='{damaged}'"
            )
            assert repair(bad, str(uuid4())) != "OK"
            assert (
                exception_drill(w, env, observer_password, damaged, rebuild=True) == bad
            )
            with db.transaction():
                assert repair(bad, str(uuid4())) == "OK"
                raise psycopg.Rollback()
            assert (
                w.sql(f"SELECT count(*) FROM account_balance_snapshots WHERE {where}")
                == "0"
            )
            repair_key = str(uuid4())
            for _ in range(2):
                assert repair(bad, repair_key) == "OK"
            assert repair(bad, str(uuid4())) == "STATE_CONFLICT"

            def close_rebuild(exception, old_run):
                assert resolve(exception, 4, validate, old_run) == "STATE_CONFLICT"
                proof = stage_proof(entry, entry["reference"], now(), 0)
                if (
                    os.environ.get("CHECK_CLOSURE_EXPIRY") == "1"
                    and exception != first_rebuild
                ):
                    pid = db.info.backend_pid
                    w.sql(f"""SELECT pg_sleep(greatest(0,extract(epoch FROM
                        (totals#>>'{{provider,watermark}}')::timestamptz+interval '285 seconds'-clock_timestamp())))
                        FROM reconciliation_runs WHERE id='{proof}'""")
                    with ThreadPoolExecutor(2) as pool:
                        locker = pool.submit(
                            w.sql,
                            f"""BEGIN;
                            SELECT id FROM accounts WHERE tenant_id='{T}' AND id='{PAYER}' FOR UPDATE;
                            SELECT pg_sleep(20); COMMIT""",
                        )
                        for _ in range(50):
                            if (
                                w.sql(
                                    "SELECT count(*) FROM pg_stat_activity WHERE query LIKE 'BEGIN%FOR UPDATE%pg_sleep(20)%' AND wait_event='PgSleep'"
                                )
                                == "1"
                            ):
                                break
                            time.sleep(0.1)
                        else:
                            raise AssertionError("missing account lock")
                        assert (
                            w.sql(
                                f"SELECT clock_timestamp() < (totals#>>'{{provider,watermark}}')::timestamptz+interval '5 minutes' FROM reconciliation_runs WHERE id='{proof}'"
                            )
                            == "t"
                        )
                        pending = pool.submit(resolve, exception, 4, validate, proof)
                        for _ in range(50):
                            if (
                                w.sql(f"SELECT cardinality(pg_blocking_pids({pid}))>0")
                                == "t"
                            ):
                                break
                            time.sleep(0.1)
                        else:
                            raise AssertionError(
                                "closure never waited for account lock"
                            )
                        locker.result()
                        assert pending.result() == "STATE_CONFLICT"
                    print(
                        "PASS closure denied after watermark expired while waiting for account lock"
                    )
                    proof = stage_proof(entry, entry["reference"], now(), 0)
                closure = str(uuid4())
                for _ in range(2):
                    assert resolve(exception, 4, validate, proof, closure) == "OK"
                assert (
                    resolve(exception, 4, validate, old_run, closure)
                    == "IDEMPOTENCY_CONFLICT"
                )
                assert (
                    w.sql(
                        f"SELECT state FROM reconciliation_exceptions WHERE id='{exception}'"
                    )
                    == "RECONCILED"
                )
                assert (
                    w.sql(
                        f"SELECT count(*) FROM outbox WHERE aggregate_id='{exception}' AND payload->>'status'='RECONCILED'"
                    )
                    == "1"
                )
                return proof

            first_rebuild = bad
            close_rebuild(bad, damaged)
            assert (
                w.sql(
                    f"SELECT materialized_balance_minor FROM account_balance_snapshots WHERE {where}"
                )
                == original
            )
            w.sql(
                f"UPDATE account_balance_snapshots SET materialized_balance_minor=materialized_balance_minor+1 WHERE {where}"
            )
            damaged = stage_proof(entry, entry["reference"], now(), 1)
            bad = exception_drill(w, env, observer_password, damaged, rebuild=True)
            w.sql(
                f"UPDATE account_balance_snapshots SET materialized_balance_minor=materialized_balance_minor+1 WHERE {where}"
            )
            stale = str(uuid4())
            assert repair(bad, stale) == "STATE_CONFLICT"
            assert w.sql(
                f"SELECT materialized_balance_minor FROM account_balance_snapshots WHERE {where}"
            ) == str(int(original) + 2)
            damaged = stage_proof(entry, entry["reference"], now(), 1)
            replacement = exception_drill(
                w, env, observer_password, damaged, rebuild=True
            )
            assert repair(replacement, str(uuid4())) == "OK"
            assert repair(bad, stale) == "STATE_CONFLICT"
            assert (
                w.sql(
                    f"SELECT materialized_balance_minor FROM account_balance_snapshots WHERE {where}"
                )
                == original
            )
            assert (
                w.sql(
                    f"SELECT count(*) FROM ledger_postings WHERE tenant_id='{T}' AND posting_type='PAYMENT'"
                )
                == "1"
            )
            assert (
                w.sql(
                    f"SELECT count(*) FROM audit_log WHERE tenant_id='{T}' AND action='BALANCES_REBUILT'"
                )
                == "2"
            )
            proof = close_rebuild(replacement, damaged)
            assert resolve(bad, 4, validate, proof) == "STATE_CONFLICT"
            print(
                "PASS fresh balance closure, stale evidence and missing repair denied, idempotent terminal event"
            )
            print(
                "PASS approved missing and corrupt balance rebuild, stale approval rejection, rollback, replay, exact reconciliation without repost"
            )

            failed_row = entry | {"status": "FAILED"}
            disputed = stage_proof(failed_row, entry["reference"], now(), 1)
            failure = exception_drill(
                w, env, observer_password, disputed, compensate=True
            )
            secret = secrets.token_hex(32)
            staff = str(uuid4())
            w.sql(f"""INSERT INTO users(tenant_id,id,external_subject,status) VALUES ('{T}','{staff}','{staff}','ACTIVE');
                INSERT INTO wallet_sessions(tenant_id,id,user_id,expires_at) VALUES ('{T}','{staff}','{staff}',now()+interval '1 hour');
                INSERT INTO role_grants(tenant_id,id,user_id,role,scope,granted_at)
                VALUES ('{T}',gen_random_uuid(),'{staff}','ADMIN','RECONCILIATION',now()),
                       ('{T}',gen_random_uuid(),'{staff}','ADMIN','COMPENSATION',now());
                CREATE ROLE repair_operator LOGIN PASSWORD '{secret}' IN ROLE sentinel_compensator;
                INSERT INTO compensation_operators VALUES ('repair_operator','{T}','{U}');
                INSERT INTO role_grants(tenant_id,id,user_id,role,scope,granted_at)
                VALUES ('{T}',gen_random_uuid(),'{U}','ADMIN','COMPENSATION',now())""")
            with psycopg.connect(
                env["RECONCILE_URL"],
                user="repair_operator",
                password=secret,
                autocommit=True,
            ) as operator:

                def compensate(run, cmd=None, version=4, ref=None):
                    return operator.execute(
                        "SELECT compensate_payment(%s,%s,%s,%s,%s,%s)",
                        (T, failure, version, run, cmd or str(uuid4()), ref or uuid4()),
                    ).fetchone()[0]

                assert compensate(disputed)["result"] == "STATE_CONFLICT"
                unclear = stage_proof(
                    entry | {"status": "UNKNOWN"}, entry["reference"], now(), 1
                )
                assert compensate(unclear)["result"] == "STATE_CONFLICT"
                own = stage_proof(failed_row, entry["reference"], now(), 1)
                assert compensate(own)["result"] == "STATE_CONFLICT"
                denied_case = w.sql(
                    f"SELECT id FROM reconciliation_exceptions WHERE tenant_id='{T}' AND run_id='{own}'"
                )
                seller = w.sql(
                    f"SELECT a.owner_id FROM accounts a JOIN ledger_entries l ON (a.tenant_id,a.id)=(l.tenant_id,l.account_id) WHERE l.tenant_id='{T}' AND l.posting_id='{entry['reference']}' AND l.direction='CREDIT'"
                )
                w.sql(f"""INSERT INTO role_grants(tenant_id,id,user_id,role,scope,granted_at)
                    VALUES ('{T}',gen_random_uuid(),'{seller}','ANALYST','RECONCILIATION',now())""")

                def assign_case(version, actor):
                    assert (
                        db.execute(
                            "SELECT investigate_exception(%s,%s,%s,%s,%s,%s)",
                            (T, denied_case, version, actor, U, str(uuid4())),
                        ).fetchone()[0]
                        == "OK"
                    )

                def case_action(actor, action, version, body):
                    return w.call(
                        f"/admin/reconciliation/exceptions/{denied_case}/{action}",
                        body,
                        token=w.token(user=actor),
                        tag=f'"{version}"',
                        key=str(uuid4()),
                    )

                body = dict(resolution_code="COMPENSATE", evidence_refs=[own])
                assign_case(1, seller)
                assert case_action(seller, "proposals", 2, body).status_code == 403
                assert resolve(denied_case, 2, "escalate", own) == "OK"
                independent = w.sql(
                    f"SELECT proposed_by FROM reconciliation_exceptions WHERE tenant_id='{T}' AND id='{failure}'"
                )
                assign_case(3, independent)
                assert case_action(independent, "proposals", 4, body).status_code == 200
                pin = w.sql(
                    f"SELECT proposal_digest FROM reconciliation_exceptions WHERE tenant_id='{T}' AND id='{denied_case}'"
                )
                assert (
                    case_action(
                        U,
                        "approvals",
                        5,
                        dict(sha256=pin, reason_code="APPROVE_COMPENSATION"),
                    ).status_code
                    == 403
                )
                assert resolve(denied_case, 5, "escalate", own) == "OK"
                print(
                    "PASS assigned recipient proposal and assigned payer approval denied through Core HTTP"
                )
                w.sql(
                    f"UPDATE compensation_operators SET user_id='{staff}' WHERE login='repair_operator'"
                )
                confirm = stage_proof(
                    failed_row, entry["reference"], now(), 1, token=w.token(user=staff)
                )
                assert compensate(confirm, version=3)["result"] == "VERSION_CONFLICT"
                successor = str(uuid4())
                wallet = f"tenant_id='{T}' AND id=(SELECT account_id FROM ledger_entries WHERE tenant_id='{T}' AND posting_id='{entry['reference']}' AND direction='CREDIT')"

                w.sql(f"""INSERT INTO users(tenant_id,id,external_subject,status) VALUES ('{T}','{successor}','{successor}','ACTIVE');
                    UPDATE accounts SET owner_id='{successor}' WHERE {wallet}""")
                assert compensate(confirm)["result"] == "STATE_CONFLICT"
                w.sql(f"UPDATE accounts SET owner_id='{seller}' WHERE {wallet}")
                print(
                    "PASS changed recipient ownership blocks reversal to successor wallet"
                )
                with operator.transaction():
                    assert compensate(confirm)["result"] == "OK"
                    raise psycopg.Rollback()
                assert (
                    w.sql(
                        f"SELECT count(*) FROM ledger_postings WHERE tenant_id='{T}' AND posting_type='COMPENSATION'"
                    )
                    == "0"
                )
                command_key = str(uuid4())
                reference = uuid4()
                paid = compensate(confirm, command_key, ref=reference)
                assert paid["result"] == "OK", paid
                w.sql(
                    f"UPDATE compensation_operators SET user_id='{U}' WHERE login='repair_operator'"
                )
                denied = compensate(confirm, command_key, ref=reference)
                assert (
                    denied["result"] == "STATE_CONFLICT"
                    and denied["posting_id"] is None
                )
                w.sql(
                    f"UPDATE compensation_operators SET user_id='{staff}' WHERE login='repair_operator'"
                )
                print(
                    "PASS payer denied despite operator grants, separate staff execution and reassigned login receipt isolation"
                )
                assert compensate(confirm, command_key, ref=reference) == paid
                alias = str(uuid4())
                assert compensate(confirm, alias, ref=reference) == paid
                assert compensate(confirm, alias)["result"] == "IDEMPOTENCY_CONFLICT"
                assert (
                    compensate(unclear, ref=reference)["result"]
                    == "CLIENT_REFERENCE_CONFLICT"
                )
                w.sql(
                    f"CREATE ROLE repair_rotated LOGIN PASSWORD '{secret}' IN ROLE sentinel_compensator; UPDATE compensation_operators SET login='repair_rotated' WHERE login='repair_operator'"
                )
                assert (
                    compensate(confirm, command_key, ref=reference)["result"]
                    == "FORBIDDEN"
                )
                with psycopg.connect(
                    env["RECONCILE_URL"],
                    user="repair_rotated",
                    password=secret,
                    autocommit=True,
                ) as rotated:
                    assert (
                        rotated.execute(
                            "SELECT compensate_payment(%s,%s,%s,%s,%s,%s)",
                            (T, failure, 4, confirm, command_key, reference),
                        ).fetchone()[0]
                        == paid
                    )
                w.sql(
                    "UPDATE compensation_operators SET login='repair_operator' WHERE login='repair_rotated'"
                )
                assert (
                    compensate(unclear, command_key)["result"] == "IDEMPOTENCY_CONFLICT"
                )
                assert compensate(confirm)["result"] == "STATE_CONFLICT"
                assert (
                    w.sql(
                        f"SELECT reversal_of FROM ledger_postings WHERE tenant_id='{T}' AND id='{paid['posting_id']}'"
                    )
                    == entry["reference"]
                )
                assert (
                    w.sql(
                        f"SELECT count(*) FROM audit_log WHERE tenant_id='{T}' AND action='PAYMENT_COMPENSATED'"
                    )
                    == "1"
                )
                assert (
                    w.sql(
                        f"SELECT materialized_balance_minor FROM account_balance_snapshots WHERE {where}"
                    )
                    == "10000000"
                )
                w.sql(
                    f"UPDATE role_grants SET revoked_at=now() WHERE tenant_id='{T}' AND scope='COMPENSATION'"
                )
                assert (
                    compensate(confirm, command_key, ref=reference)["result"]
                    == "FORBIDDEN"
                )
            deliver()
            assert resolve(failure, 4, validate, confirm) == "STATE_CONFLICT"
            related = exception_drill(
                w, env, observer_password, confirm, compensate=True
            )
            assert related != failure
            checked = stage_proof(failed_row, entry["reference"], now(), 0)
            assert (
                w.sql(
                    f"SELECT totals#>>'{{provider,compensated}}' FROM reconciliation_runs WHERE id='{checked}'"
                )
                == "1"
            )
            assert resolve(related, 4, validate, checked) == "STATE_CONFLICT"
            assert resolve(failure, 4, validate, checked) == "OK"
            assert resolve(related, 4, validate, checked) == "OK"
            assert (
                w.sql(
                    f"SELECT state FROM reconciliation_exceptions WHERE tenant_id='{T}' AND id='{denied_case}'"
                )
                == "UNRESOLVED"
            )
            print(
                "PASS rejected payer observation remains escalated after independent staff compensation"
            )
            assert (
                w.sql(
                    f"SELECT count(*) FROM ledger_postings WHERE tenant_id='{T}' AND posting_type='COMPENSATION'"
                )
                == "1"
            )
            print(
                "PASS separately approved confirmation closes only after original dispute, single compensation"
            )
            print(
                "PASS recovery across login rotation, reference and key conflicts, fresh compensation closure"
            )
            print(
                "PASS explicit operator compensation after approved signed failure, UNKNOWN denied, rollback, replay and revoked grant, exact reversal and live parity"
            )


def notification_drill(w):
    path = "/me/notifications"
    items = check(w.call(path), 200)["items"]
    assert len(items) == 2
    assert {x["template_key"] for x in items} == {"TRANSFER_READY", "TRANSFER_POSTED"}
    posted = next(x for x in items if x["template_key"] == "TRANSFER_POSTED")
    ack = check(w.call(f"{path}/{posted['id']}/ack", key=str(uuid4()), tag='"1"'), 200)
    assert ack["status"] == "PENDING" and ack["version"] == 2
    password = secrets.token_hex(32)
    w.sql(
        f"""CREATE ROLE "sg_notify_{T}" LOGIN PASSWORD '{password}' IN ROLE sentinel_notification"""
    )
    port = w.pg.ports["5432/tcp"][0]["HostPort"]
    dsn = f"postgresql://sg_notify_{T}:{password}@127.0.0.1:{port}/postgres"
    started = time.monotonic()
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pipeline.notifications",
            "--tenant",
            T,
            "--batch",
            "1",
            "--interval",
            "1",
            "--cycles",
            "3",
        ],
        capture_output=True,
        env=os.environ | {"NOTIFICATION_DSN": dsn},
        timeout=45,
    )
    assert result.returncode == 0 and time.monotonic() - started >= 2
    assert result.stdout.splitlines() == [
        b"processed=1",
        b"processed=1",
        b"processed=0",
    ]
    delivered = check(w.call(path), 200)["items"]
    assert all(row["status"] == "DELIVERED" for row in delivered)
    assert next(row for row in delivered if row["id"] == posted["id"]) == ack | {
        "version": 3,
        "status": "DELIVERED",
    }
    print(
        "PASS scheduled bounded notification batches, idle cycle and independent owner acknowledgment"
    )
    return delivered


def verify(stack, w):
    receipt = check(send(w, create(w)), 200)
    assert receipt["state"] == "POSTED"
    delivered = notification_drill(w)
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
    env.pop("RECONCILE_SETTLEMENT_REF", None)
    env.pop("RECONCILE_SOURCE_REF", None)
    env.pop("RECONCILE_WORKER", None)
    env.pop("RECONCILE_SCOPE", None)
    env.pop("RECONCILE_RUN_ID", None)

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
    configs = kafka(stack, topics + list(reconciliation_check.TOPICS))
    expected_notices = (
        dbs["sender"]
        .execute("""
        SELECT event_id::text, producer_source, tenant_id::text, event_type,
               aggregate_id::text, aggregate_version, payload,
               to_jsonb(o)-ARRAY['partition_key','aggregate_type','published_at','created_at']
        FROM outbox o WHERE event_type LIKE 'notifications.%'
    """)
        .fetchall()
    )
    assert len(expected_notices) == 5
    for row in expected_notices:
        for field in ("occurred_at", "available_at"):
            row[7][field] = row[7][field].replace("+00:00", "Z")
    for item in delivered:
        events = sorted(
            (row[5], row[3], row[6]["status"])
            for row in expected_notices
            if row[4] == item["id"]
        )
        assert events == [(1, "notifications.requested.v1", "PENDING")] + [
            (
                i,
                "notifications.status.v1",
                "DELIVERED" if i == item["version"] else "PENDING",
            )
            for i in range(2, item["version"] + 1)
        ]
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
        received = db.execute(
            """
            SELECT event_id,source,tenant,topic,aggregate_id,seq,body->'payload',body
            FROM stream.inbox WHERE scope=%s AND consumer_name='projection' AND topic LIKE 'notifications.%%'
        """,
            (scope,),
        ).fetchall()
        assert sorted(received) == sorted(expected_notices)
    assert check(w.call("/me/notifications"), 200)["items"] == delivered
    assert (
        w.sql(f"SELECT count(*) FROM notification_deliveries WHERE tenant_id='{T}'")
        == "2"
    )
    print(
        "PASS exact notification request and status envelopes in live and replay inboxes without redelivery"
    )
    good = report(0, make=True)
    assert good["live"] == {"expected": 6, "observed": 6}
    print("PASS make reconcile live and Core", good)
    provider_drill(
        w, env, receipt, lambda: reconciliation_check.deliver_payment(dbs, configs)
    )
    reconciliation_check.verify_delivery(dbs, configs)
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
    sender = dbs["sender"]
    producer = publisher(configs["sender"])
    for denied in [replay, dbs["viewer"]]:
        try:
            redeliver(denied, producer)
        except psycopg.errors.InsufficientPrivilege:
            continue
        raise AssertionError("non-relay recovery")
    before_marks = sender.execute(
        "SELECT event_id,published_at FROM outbox ORDER BY event_id"
    ).fetchall()
    w.sql(
        f"DELETE FROM stream.inbox WHERE tenant='{T}' AND scope='live' AND consumer_name='projection' AND (aggregate_id='{PAYER}' AND posting IS NOT NULL OR topic='payments.posted.v1')"
    )
    assert report(1)["errors"]["missing_inbox"] == 6
    viewer = dbs["viewer"]
    with viewer.transaction():
        viewer.execute(
            "INSERT INTO stream.dlq(scope,consumer_name,ref,reason) VALUES('live','projection','test-lock','test')"
        )
        try:
            with sender.transaction():
                sender.execute("SET LOCAL lock_timeout='300ms'")
                redeliver(sender, producer)
        except psycopg.errors.LockNotAvailable:
            pass
        else:
            raise AssertionError("recovery did not wait for quarantine")
        raise psycopg.Rollback()
    with sender.transaction():
        assert sender.execute(
            "SELECT count(*) FROM stream.missing_financial(128)"
        ).fetchone() == (6,)
        try:
            with viewer.transaction():
                viewer.execute("SET LOCAL lock_timeout='300ms'")
                viewer.execute(
                    "INSERT INTO stream.dlq(scope,consumer_name,ref,reason) VALUES('live','projection','test-lock','test')"
                )
        except psycopg.errors.LockNotAvailable:
            pass
        else:
            raise AssertionError("quarantine did not wait for recovery")
    print(
        "PASS live recovery and quarantine serialize in both directions across independent connections"
    )
    assert redeliver(sender, producer, limit=2) == 2
    assert redeliver(sender, producer) == 6
    c = reader(configs["viewer"], topics)
    try:
        for _ in range(8):
            assert consume(dbs["viewer"], c)
    finally:
        c.close()
    assert redeliver(sender, producer) == 0
    assert (
        sender.execute(
            "SELECT event_id,published_at FROM outbox ORDER BY event_id"
        ).fetchall()
        == before_marks
    )
    assert report(0)["live"] == {"expected": 9, "observed": 9}
    assert dbs["viewer"].execute("SELECT count(*) FROM stream.dlq").fetchone() == (0,)
    print(
        "PASS same-ID live recovery of missing wallet history and posted events, duplicate delivery, unchanged publication times and zero discrepancy"
    )
    viewer = dbs["viewer"]
    w.sql(f"DELETE FROM stream.inbox WHERE {where}")
    event = sender.execute(
        "SELECT to_jsonb(o)-ARRAY['partition_key','aggregate_type','published_at','created_at'] FROM outbox o WHERE aggregate_id=%s AND event_type='account.ledger.changed.v1' AND aggregate_version=2",
        (PAYER,),
    ).fetchone()[0]
    for stamp in ("occurred_at", "available_at"):
        event[stamp] = event[stamp].replace("+00:00", "Z")
    producer.produce(
        event["event_type"], key=b"wrong", value=json.dumps(event).encode()
    )
    assert producer.flush(15) == 0
    c = reader(configs["viewer"], topics)
    try:
        assert consume(viewer, c)
    finally:
        c.close()
    assert viewer.execute(
        "SELECT tenant_at_capture::text FROM stream.dlq"
    ).fetchall() == [(T,)]
    repair(viewer)
    try:
        redeliver(sender, producer)
    except psycopg.errors.InsufficientPrivilege as exc:
        assert "QUARANTINE_REVIEW_REQUIRED" in str(exc)
    else:
        raise AssertionError("live quarantine bypass")
    assert report(1)["errors"]["missing_inbox"] == 1
    print(
        "PASS wrong partition quarantined, gap repair and financial redelivery blocked pending owner review"
    )
    secret = secrets.token_hex(32)
    w.sql(f"""CREATE ROLE data_owner LOGIN PASSWORD '{secret}';
        GRANT USAGE ON SCHEMA stream TO data_owner;
        GRANT EXECUTE ON FUNCTION stream.approve_redrive,stream.approve_missing_delivery TO data_owner;
        INSERT INTO stream.redrive_owners(login,tenant,team) VALUES('data_owner','{T}','data-engineering')""")
    ref = viewer.execute("SELECT ref FROM stream.dlq").fetchone()[0]
    cmd = uuid4()
    with psycopg.connect(
        env["RECONCILE_URL"], user="data_owner", password=secret, autocommit=True
    ) as owner:

        def approve(e, tenant=T):
            return owner.execute(
                "SELECT stream.approve_redrive(%s,'viewer',%s,%s,%s,%s)",
                (tenant, ref, event["producer_source"], e, cmd),
            ).fetchone()[0]

        assert approve(uuid4(), uuid4()) == "FORBIDDEN"
        assert approve(uuid4()) == "EVIDENCE_MISMATCH"
        for _ in range(2):
            assert approve(event["event_id"]) == "APPROVED"
        assert approve(uuid4()) == "CONFLICT"

    def confirm():
        return viewer.execute("SELECT stream.confirm_redrive(%s)", (cmd,)).fetchone()[0]

    assert confirm() == "PENDING"
    w.sql("DELETE FROM stream.redrive_owners WHERE login='data_owner'")
    try:
        redrive(sender, producer, cmd)
    except psycopg.errors.InsufficientPrivilege:
        pass
    else:
        raise AssertionError("revoked owner")
    w.sql(
        f"INSERT INTO stream.redrive_owners(login,tenant,team) VALUES('data_owner','{T}','data-engineering')"
    )
    previous = cmd
    with psycopg.connect(
        env["RECONCILE_URL"], user="data_owner", password=secret, autocommit=True
    ) as owner:
        assert approve(event["event_id"]) == "CONFLICT"
        cmd = uuid4()
        assert approve(event["event_id"]) == "APPROVED"
    assert (
        w.sql(
            f"SELECT count(*) FROM stream.redrives WHERE id='{previous}' AND superseded_at IS NOT NULL AND dispatched_at IS NULL"
        )
        == "1"
    )
    print(
        "PASS revoked owner regrant requires new approval and preserves previous decision"
    )
    with sender.transaction():
        assert redrive(sender, producer, cmd) == 1
        raise psycopg.Rollback()
    assert redrive(sender, producer, cmd) == 1
    assert redrive(sender, producer, cmd) == 0
    assert confirm() == "PENDING"
    # Simulate a consumer that committed both offsets but lost its local inbox.
    c = reader(configs["viewer"], topics)
    try:
        for _ in range(2):
            msg = c.poll(15)
            assert (
                msg
                and not msg.error()
                and json.loads(msg.value())["event_id"] == event["event_id"]
            )
            committed = c.commit(message=msg, asynchronous=False)
            assert committed and not any(part.error for part in committed)
            assert any(
                part.topic == msg.topic()
                and part.partition == msg.partition()
                and part.offset == msg.offset() + 1
                for part in committed
            )
            last_offset = msg.offset()
            partition = msg.partition()
    finally:
        c.close()
    lost = cmd
    cmd = uuid4()
    with psycopg.connect(
        env["RECONCILE_URL"], user="data_owner", password=secret, autocommit=True
    ) as owner:

        def retry(prior, new):
            return owner.execute(
                "SELECT stream.approve_missing_delivery(%s,%s,%s)", (T, prior, new)
            ).fetchone()[0]

        assert retry(lost, lost) == "CONFLICT"
        assert retry(lost, cmd) == retry(lost, cmd) == "APPROVED"
        assert retry(lost, uuid4()) == "CONFLICT"
        assert retry(cmd, uuid4()) == "CONFLICT"
        try:
            redrive(sender, producer, lost)
        except psycopg.errors.InsufficientPrivilege:
            pass
        else:
            raise AssertionError("superseded dispatch")
        assert redrive(sender, producer, cmd) == 1
        assert redrive(sender, producer, cmd) == 0
        c = reader(configs["viewer"], topics)
        try:
            from confluent_kafka import TopicPartition

            saved = c.committed(
                [TopicPartition(event["event_type"], partition)], timeout=10
            )
            assert (
                len(saved) == 1
                and not saved[0].error
                and saved[0].offset == last_offset + 1
            )
            assert consume(viewer, c)
        finally:
            c.close()
        assert retry(cmd, uuid4()) == "CONFLICT"
    print(
        "PASS lost inbox after offset commit requires fresh owner approval, idempotent retry and predecessor fencing"
    )
    assert confirm() == confirm() == "CONFIRMED"
    assert viewer.execute(
        "SELECT count(*) FROM stream.dlq WHERE resolved_at IS NOT NULL"
    ).fetchone() == (1,)
    assert redeliver(sender, producer) == 0
    assert report(0)["live"] == {"expected": 9, "observed": 9}
    print(
        "PASS scoped owner approval, wrong tenant and identity denied, owner scope withdrawal, rollback, duplicate Kafka delivery and exact inbox confirmation"
    )
    event = sender.execute(
        "SELECT to_jsonb(o)-ARRAY['partition_key','aggregate_type','published_at','created_at'] FROM outbox o WHERE event_type='payments.posted.v1' LIMIT 1"
    ).fetchone()[0]
    for stamp in ("occurred_at", "available_at"):
        event[stamp] = event[stamp].replace("+00:00", "Z")
    payment_where = f"tenant='{T}' AND scope='live' AND consumer_name='projection' AND event_id='{event['event_id']}'"
    w.sql(f"DELETE FROM stream.inbox WHERE {payment_where}")
    producer.produce(
        event["event_type"], key=b"wrong", value=json.dumps(event).encode()
    )
    assert producer.flush(15) == 0
    c = reader(configs["viewer"], topics)
    try:
        assert consume(viewer, c)
        ref = viewer.execute(
            "SELECT ref FROM stream.dlq WHERE resolved_at IS NULL"
        ).fetchone()[0]
        cmd = uuid4()
        with psycopg.connect(
            env["RECONCILE_URL"], user="data_owner", password=secret, autocommit=True
        ) as owner:
            assert approve(event["event_id"]) == "APPROVED"
        assert redrive(sender, producer, cmd) == 1
        assert consume(viewer, c)
    finally:
        c.close()
    w.sql(f"UPDATE stream.inbox SET delta=1 WHERE {payment_where}")
    assert confirm() == "PENDING"
    w.sql(f"UPDATE stream.inbox SET delta=NULL WHERE {payment_where}")
    assert confirm() == "CONFIRMED"
    assert report(0)["live"] == {"expected": 9, "observed": 9}
    print(
        "PASS payment quarantine remains open on unexpected movement until exact confirmation"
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
    if not __debug__:
        raise SystemExit("Assertions required")
    with ExitStack() as stack:
        verify(stack, stack.enter_context(sandbox()))
