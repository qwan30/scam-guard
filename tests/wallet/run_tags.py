"""G12/G14/G07 report tag lifecycle with real tenant jobs and payment authority."""

import json
import os
import secrets
import subprocess
import sys
import time
from collections import Counter
from datetime import UTC, datetime, timedelta

import psycopg
from psycopg.conninfo import make_conninfo

from sandbox import CORE
from run import check, check_journal, control, create, path, problem, send
from run_protect import decide
from run_reports import (
    Worker,
    act,
    analyst,
    assign,
    evidence,
    grant,
    interaction,
    login,
    payments,
    receipt,
    reviewer_grant,
    staff,
    submit,
)
from sandbox import T, sandbox, uid


def directory(w, n):
    entity = uid()
    w.sql(f"""INSERT INTO canonical_entities(tenant_id,id,canonical_type,institution,account_key,
        owner_epoch,source_authority,valid_from,status,revision)
        VALUES('{T}','{entity}','ACCOUNT','BANK01',repeat('{n}',64),1,'MOCK_DIRECTORY',now(),'ACTIVE',1);
        INSERT INTO payee_directory SELECT tenant_id,id,destination_ref,'{entity}',1,'Thu','Thu',
        now()+interval '1 day',false FROM recipients WHERE tenant_id='{T}' and id='{interaction(n)["subject_ref"]}'""")
    return entity


def tag_service(w):
    name = f"sg_tag_{T}"
    password = secrets.token_hex(32)
    w.sql(f"""CREATE ROLE "{name}" LOGIN PASSWORD '{password}' IN ROLE sentinel_tag""")
    return make_conninfo(w.env["WALLET_DATABASE_URL"][5:], user=name, password=password)


def cli(dsn, *args, expected="OK"):
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pipeline.tags",
            "--tenant",
            T,
            *args,
        ],
        env={**os.environ, "TAG_DSN": dsn},
        capture_output=True,
        text=True,
        timeout=25,
    )
    assert result.returncode == 0 and result.stdout.strip() == expected, result.stderr[
        :150
    ]


def expire(dsn, count):
    cli(dsn, "expire", "--batch", "10", expected=f"processed={count}")


def reviewed_warning(w, author, token, reviewer):
    held = create(w, 4)
    assert held.json()["state"] == "HELD", held.text
    decide(w, held.json()["transfer_id"], "RELEASE", (author, token, reviewer))
    released = w.call(path(held))
    current = check(released, 200)
    assert current["state"] == "WARN_PENDING", released.text
    decision = json.loads(
        w.sql(
            f"select envelope from risk_decisions where tenant_id='{T}' and id='{current['decision_id']}'"
        )
    )
    controls = {item["type"]: item for item in decision["required_controls"]}
    scope = decision["review_scope"]
    assert scope["review_grant_id"]
    granted = set(scope["reason_instance_ids"])
    assert granted and granted == set(controls["REVIEW_GRANT"]["waivable_reason_ids"])
    warned = set(controls["WARN_ACK"]["reason_instance_ids"])
    assert warned and granted.isdisjoint(warned)
    problem(send(w, released), 422, "CONTROL_INCOMPLETE")
    ack = check(
        send(
            w,
            released,
            "warning-acknowledgements",
            dict(control(released), acknowledged=True),
        ),
        200,
    )
    current = w.call(path(held))
    check(current, 200)
    return current, dict(control(current), completion_ids=[ack["completion_id"]])


def action(w, token, *args, expected="OK"):
    result = subprocess.run(
        ["java", "-jar", CORE / "target/wallet-1.0.0.jar", "report-action", *args],
        input=token,
        text=True,
        capture_output=True,
        env=w.env,
        timeout=45,
    )
    assert token not in result.stdout + result.stderr
    assert result.returncode == int(expected != "OK")
    assert result.stdout.strip() == expected, result.stdout[-100:]


def exercise(w):
    check(send(w, create(w)), 200)
    before = payments(w)
    actor, token = analyst(w)
    verifier, peer = analyst(w)
    independent, other = analyst(w)
    for who in (actor, verifier, independent):
        reviewer_grant(w, who)
    consent = grant(w)
    with login(w, "evidence") as conn:
        worker = Worker(
            conn, T, w.env["WALLET_OBJECT_ROOT"], secrets.token_bytes(32), None
        )
        eid = evidence(w, worker, consent)["evidence_id"]
    dsn = tag_service(w)

    def service(statement, params, tenant=T):
        with psycopg.connect(dsn, connect_timeout=5) as db:
            db.execute("select set_config('app.tenant_id',%s,true)", (tenant,))
            return db.execute(statement, params).fetchone()[0]

    def live(tag):
        return (
            w.sql(
                f"begin;set local app.tenant_id='{T}';select tag_live('{tag}');commit;"
            )
            == "t"
        )

    def stage(n, seconds=600):
        entity = directory(w, n)
        body = dict(interaction(n), evidence_ids=[eid])
        if n == 2:
            body["subject_ref"] = create(w, n).json()["transfer_id"]
        rid = check(submit(w, body), 201)["id"]
        tag = uid()
        due = datetime.now(UTC) + timedelta(minutes=10)

        def propose(version=3, tenant=T, tid=tag):
            return service(
                "select tag_propose(%s,%s,%s,0.95,%s,%s)",
                (tid, rid, version, due, secrets.token_hex(16)),
                tenant,
            )

        assert propose(1) == "STATE_CONFLICT"
        assign(w, rid, actor, token, peer)
        if n == 1:
            args = ("triage", rid, "1", "SOURCE_CHECKED", eid)
            action(w, "invalid.token.value", *args, expected="AUTHENTICATION_REQUIRED")
            action(
                w,
                w.token(user=actor, ttl=-60),
                *args,
                expected="AUTHENTICATION_REQUIRED",
            )
            action(w, token, *args)
            action(w, token, *args)
            action(w, peer, "verify", rid, "2", "CORROBORATED", eid)
        else:
            act(w, actor, rid, "triage", 1, "SOURCE_CHECKED", eid)
            act(w, verifier, rid, "verify", 2, "CORROBORATED", eid)
        receipt(w, rid, "VERIFIED", 3)
        if n in (1, 2):
            replacement = uid()
            w.sql(f"""insert into canonical_entities(tenant_id,id,canonical_type,institution,account_key,
                owner_epoch,source_authority,valid_from,status,revision)
                values('{T}','{replacement}','ACCOUNT','BANK01',repeat('{n + 4}',64),2,'MOCK_DIRECTORY',now(),'ACTIVE',1);
                update payee_directory set canonical_id='{replacement}',owner_epoch=2 where tenant_id='{T}' and canonical_id='{entity}'""")
            assert propose() == "STATE_CONFLICT"
            w.sql(
                f"update payee_directory set canonical_id='{entity}',owner_epoch=1 where tenant_id='{T}' and canonical_id='{replacement}'"
            )
            print("PASS remapped recipient cannot inherit earlier report")
        assert propose(2) == "VERSION_CONFLICT"
        assert propose(tenant=T[:-1] + "2") == "FORBIDDEN"
        due = datetime.now(UTC) + timedelta(seconds=seconds)
        if n == 1:
            cli(
                dsn,
                "propose",
                "--tag",
                tag,
                "--report",
                rid,
                "--version",
                "3",
                "--confidence",
                "0.95",
                "--deadline",
                due.isoformat(),
            )
        else:
            assert propose() == "OK"
        assert propose() == "OK"
        assert propose(tid=uid()) == "STATE_CONFLICT"
        assert not live(tag)
        assert (
            w.sql(
                f"select entity_ref,status,version from risk_tags where tenant_id='{T}' and id='{tag}'"
            )
            == f"{entity}|CANDIDATE|1"
        )
        return tag, rid

    def verify(tag, who=independent, version=1):
        return staff(
            w,
            who,
            f"tag_verify('{who}',now()+interval '1 hour','{tag}',{version},'{secrets.token_hex(16)}')",
        )

    def revoke(tag, version=2, source=3):
        return service(
            "select tag_revoke(%s,%s,%s,'SOURCE_CORRECTED',%s)",
            (tag, version, source, secrets.token_hex(16)),
        )

    direct, _ = stage(1)
    clear = create(w)
    assert clear.json()["state"] == "ALLOW_READY"
    assert verify(direct, actor) == "FORBIDDEN"
    assert verify(direct, verifier) == "FORBIDDEN"
    assert verify(direct, version=9) == "VERSION_CONFLICT"
    args = ("verify-tag", direct, "1", "CORROBORATED")
    action(w, peer, *args, expected="FORBIDDEN")
    action(w, other, *args)
    assert verify(direct) == "OK"
    assert live(direct)
    problem(send(w, clear), 409, "REEVALUATION_REQUIRED")
    warning = create(w)
    assert warning.json()["state"] == "WARN_PENDING", warning.text
    ack = check(
        send(
            w,
            warning,
            "warning-acknowledgements",
            dict(control(warning), acknowledged=True),
        ),
        200,
    )
    current = w.call(path(warning))
    check(current, 200)
    confirm = dict(control(current), completion_ids=[ack["completion_id"]])
    assert revoke(direct, source=1) == "VERSION_CONFLICT"
    assert revoke(direct, version=1) == "VERSION_CONFLICT"
    assert live(direct)
    cli(
        dsn,
        "revoke",
        "--tag",
        direct,
        "--version",
        "2",
        "--source-version",
        "3",
        "--reason",
        "SOURCE_CORRECTED",
    )
    assert revoke(direct) == "OK"
    assert not live(direct)
    problem(send(w, current, body=confirm), 409, "REEVALUATION_REQUIRED")
    assert create(w).json()["state"] == "ALLOW_READY"
    print(
        "PASS tenant-bound tag issuance, reviewer separation, replay, version checks and stale ALLOW/WARN confirmation fences"
    )

    cascade, rid = stage(2)
    assert verify(cascade) == "OK" and live(cascade)
    action(w, peer, "revoke", rid, "3", "SOURCE_REVOKED")
    print(
        "PASS report-action authenticated triage, replay, verification, reviewer separation and revocation"
    )
    assert not live(cascade)
    assert (
        w.sql(f"select status from risk_tags where tenant_id='{T}' and id='{cascade}'")
        == "REVOKED"
    )

    expiring, _ = stage(3, 12)
    assert verify(expiring) == "OK" and live(expiring)
    expire(dsn, 0)
    time.sleep(12.1)
    assert not live(expiring)
    expire(dsn, 1)
    expire(dsn, 0)
    assert (
        w.sql(f"select status from risk_tags where tenant_id='{T}' and id='{expiring}'")
        == "EXPIRED"
    )

    withdrawn, _ = stage(4)
    assert verify(withdrawn) == "OK" and live(withdrawn)
    approved, confirmation = reviewed_warning(
        w, actor, token, peer if verifier < independent else other
    )
    assert payments(w) == before
    key = uid()
    posted = check(send(w, approved, body=confirmation, key=key), 200)
    assert posted["state"] == "POSTED"
    replay = send(w, approved, body=confirmation, key=key)
    assert check(replay, 200) == posted
    assert replay.headers["Idempotency-Replayed"] == "true"
    transfer = approved.json()["transfer_id"]
    assert (
        w.sql(f"""select count(*) from ledger_postings p
        join payment_authorizations a on a.tenant_id=p.tenant_id and a.intent_id=p.transfer_id
        join review_grants g on g.id=a.review_grant_id and g.tenant_id=a.tenant_id
        where p.tenant_id='{T}' and p.transfer_id='{transfer}' and g.status='CONSUMED'""")
        == "1"
    )
    before = payments(w)
    print(
        "PASS scoped grant and warning acknowledgement post exactly once across replay"
    )
    released, completion = reviewed_warning(
        w, actor, token, peer if verifier < independent else other
    )
    check(w.call(f"/consents/{consent}/withdraw", key=uid(), tag='"1"'), 200)
    assert not live(withdrawn)
    problem(send(w, released, body=completion), 409, "REEVALUATION_REQUIRED")
    print(
        "PASS scoped HOLD release retains mandatory tag warning and consent withdrawal invalidates completed warning"
    )
    assert payments(w) == before
    audit = w.sql(
        f"select action from audit_log where tenant_id='{T}' and action like 'risk_tag.%'"
    )
    assert Counter(audit.splitlines()) == {
        "risk_tag.propose": 4,
        "risk_tag.verify": 4,
        "risk_tag.revoke": 2,
        "risk_tag.expire": 1,
    }, audit
    check_journal(w)
    print(
        "PASS report cascade, expiry cut-off before worker, consent withdrawal, audit counts and unchanged postings"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with sandbox(tls=True) as wallet:
        exercise(wallet)
