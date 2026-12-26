"""G12 real report receipts, role separation, source and revocation checks."""

import secrets
import time
from concurrent.futures import ThreadPoolExecutor
import psycopg
from collections import Counter
from uuid import UUID

from run import check, check_journal, create, problem, send, simultaneous, transfer
from run_appeals import grant as reviewer_grant, staff
from run_evidence_requests import Worker, evidence, grant, login, race
from run_incidents import analyst, payments
from sandbox import T, U, sandbox, uid


def submit(w, body, key=None, token=None):
    return w.call("/reports", body, key=key or uid(), token=token)


def receipt(w, rid, status, version):
    r = w.call("/reports/" + rid)
    expected = dict(id=rid, status=status, version=version)
    assert check(r, 200) == expected and r.headers["ETag"] == f'"{version}"'
    return expected


def intake(w, body):
    problem(w.call("/reports", body, method="POST"), 400, "IDEMPOTENCY_KEY_REQUIRED")
    problem(submit(w, dict(body, reason_code="UNSUPPORTED")), 400, "MALFORMED_REQUEST")
    problem(
        submit(w, dict(body, evidence_ids=body["evidence_ids"] * 2)),
        400,
        "MALFORMED_REQUEST",
    )
    problem(submit(w, dict(body, evidence_ids=[uid()])), 404, "RESOURCE_NOT_FOUND")
    rid, key = race(lambda k: submit(w, body, k), 201, "RECEIVED", 1)
    original = receipt(w, rid, "RECEIVED", 1)
    for outsider in [w.token(user=U[:-1] + "2"), w.token(tenant=T[:-1] + "2")]:
        problem(
            submit(w, dict(body, evidence_ids=[]), key, outsider),
            404,
            "RESOURCE_NOT_FOUND",
        )
        problem(w.call("/reports/" + rid, token=outsider), 404, "RESOURCE_NOT_FOUND")
    problem(
        submit(w, dict(body, reason_code="IMPERSONATION"), key),
        409,
        "IDEMPOTENCY_CONFLICT",
    )
    problem(submit(w, dict(body, evidence_ids=[])), 409, "STATE_CONFLICT")
    assert check(submit(w, body), 201) == original
    return rid, key


def interaction(n):
    return dict(subject_ref=transfer(n)["recipient_id"], reason_code="URGENT_PAYMENT")


def quota(w):
    duplicates = simultaneous(4, lambda _: submit(w, interaction(3)))
    ids = {check(r, 201)["id"] for r in duplicates}
    assert len(ids) == 1
    third = ids.pop()
    fourth = check(submit(w, interaction(4)), 201)["id"]
    replies = simultaneous(3, lambda i: submit(w, interaction(i + 5)))
    assert Counter(r.status_code for r in replies) == {201: 1, 429: 2}, [
        r.text[:150] for r in replies
    ]
    for r in replies:
        if r.status_code == 429:
            problem(r, 429, "QUOTA_EXCEEDED")
            assert (
                r.headers["Retry-After"] == "3600"
                and r.json()["retry_after_seconds"] == 3600
            )
    assert check(submit(w, interaction(3)), 201)["id"] == third
    assert (
        w.sql(
            f"select count(distinct case_id),count(distinct report_id),count(*) from case_reports where tenant_id='{T}'"
        )
        == "5|5|5"
    )
    print(
        "PASS report races, owner isolation, cross-key dedup and concurrent quota with retry guidance"
    )
    return third, fourth


def assign(w, rid, actor, token, peer):
    cid = str(
        UUID(
            w.sql(
                f"select case_id from case_reports where tenant_id='{T}' and report_id='{rid}'"
            )
        )
    )
    route = f"/cases/{cid}/reports"
    problem(w.call(route, token=token), 404, "RESOURCE_NOT_FOUND")
    check(
        w.call(
            f"/cases/{cid}/assign",
            dict(assignee_id=actor),
            token=token,
            key=uid(),
            tag='"1"',
        ),
        200,
    )
    problem(w.call(route, token=peer), 404, "RESOURCE_NOT_FOUND")
    problem(w.call(route), 403, "FORBIDDEN")
    problem(w.call(route + "?limit=101", token=token), 400, "MALFORMED_REQUEST")
    page = check(w.call(route + "?limit=1", token=token), 200)
    assert page["items"] == [receipt(w, rid, "RECEIVED", 1)]
    assert not page["has_more"] and page["next_cursor"] is None
    return route


def act(w, who, rid, verb, version, reason, source=None, expected="OK"):
    ref = f"'{UUID(source)}'" if source else "NULL"
    code = staff(
        w,
        who,
        f"""report_act('{who}',now()+interval '1 hour','{rid}','{verb}',
        {version},{ref},'{reason}','{secrets.token_hex(16)}')""",
    )
    assert code == expected, (verb, code, expected)


def assert_drift_abort(w, reviewer, rid, seed):
    dsn = w.env["WALLET_DATABASE_URL"][5:]

    def connect():
        return psycopg.connect(
            dsn,
            user=w.env["WALLET_DATABASE_USER"],
            password=w.env["WALLET_DATABASE_PASSWORD"],
        )

    with (
        ThreadPoolExecutor(max_workers=1) as pool,
        connect() as blocker,
        connect() as writer,
    ):
        blocker.execute(
            "select pg_advisory_xact_lock(hashtextextended(%s,0))",
            (f"{T}/REPORT/{rid}",),
        )
        writer.execute("set local statement_timeout='20s'")
        writer.execute(
            "select set_config('app.tenant_id',%s,true),set_config('app.user_id',%s,true)",
            (T, reviewer),
        )
        task = pool.submit(
            writer.execute,
            "select report_act(%s,now()+interval '1 hour',%s,'revoke',3,null,'SOURCE_REVOKED',%s)",
            (reviewer, rid, secrets.token_hex(16)),
        )
        try:
            for _ in range(100):
                if blocker.execute(
                    "select pg_backend_pid()=any(pg_blocking_pids(%s))",
                    (writer.info.backend_pid,),
                ).fetchone()[0]:
                    break
                if task.done():
                    task.result()
                time.sleep(0.05)
            else:
                raise AssertionError("Expected authority fence wait")
            w.sql(seed)
        finally:
            blocker.commit()
        try:
            task.result(timeout=20)
        except psycopg.errors.SerializationFailure:
            writer.rollback()
        else:
            raise AssertionError("Dependency drift did not abort")
    receipt(w, rid, "VERIFIED", 3)
    print(
        "PASS concurrent tag insertion forces rollback before revocation and fresh lock plan"
    )


def exercise(wallet):
    w = wallet
    payment = check(send(w, create(w)), 200)
    before = payments(w)
    with login(w, "evidence") as conn:
        worker = Worker(
            conn, T, w.env["WALLET_OBJECT_ROOT"], secrets.token_bytes(32), None
        )
        consent = grant(w)
        eid = evidence(w, worker, consent)["evidence_id"]
        other_consent = consent
        other = evidence(w, worker, other_consent)["evidence_id"]
    body = dict(
        subject_ref=payment["transfer_id"],
        reason_code="SUSPECTED_SCAM",
        evidence_ids=[eid],
    )
    first, key = intake(w, body)
    second_body = dict(interaction(2), evidence_ids=[other])
    second_key = uid()
    second = check(submit(w, second_body, second_key), 201)["id"]
    third, fourth = quota(w)
    actor, token = analyst(w)
    reviewer, peer = analyst(w)
    reviewer_grant(w, actor)
    reviewer_grant(w, reviewer)
    route = assign(w, first, actor, token, peer)
    act(w, reviewer, first, "triage", 1, "SOURCE_CHECKED", eid, "RESOURCE_NOT_FOUND")
    act(w, actor, first, "triage", 1, "SOURCE_CHECKED", eid)
    act(w, actor, first, "verify", 2, "CORROBORATED", eid, "FORBIDDEN")
    act(w, reviewer, first, "verify", 2, "CORROBORATED", other, "STATE_CONFLICT")
    act(w, reviewer, first, "verify", 2, "CORROBORATED", eid)
    act(w, reviewer, first, "verify", 2, "CORROBORATED", eid)
    verified = receipt(w, first, "VERIFIED", 3)
    assert check(w.call(route, token=token), 200)["items"] == [verified]
    act(w, reviewer, first, "revoke", 2, "SOURCE_REVOKED", expected="VERSION_CONFLICT")
    entity, tag = uid(), uid()
    assert_drift_abort(
        w,
        reviewer,
        first,
        f"""insert into canonical_entities(tenant_id,id,canonical_type,institution,account_key,owner_epoch,
        source_authority,valid_from,status,revision) values ('{T}','{entity}','ACCOUNT','TEST',repeat('a',64),1,
        'FIXTURE',now(),'ACTIVE',1);
        insert into risk_tags(tenant_id,id,entity_ref,source_type,source_ref,status,confidence,scope,issued_at,
        expires_at,reviewer_id,version) values ('{T}','{tag}','{entity}','REPORT','{first}','VERIFIED',1,
        'PAYMENT',now(),now()+interval '1 hour','{reviewer}',1)""",
    )
    act(w, reviewer, first, "revoke", 3, "SOURCE_REVOKED")
    act(w, reviewer, first, "revoke", 4, "SOURCE_REVOKED", expected="STATE_CONFLICT")
    receipt(w, first, "REVOKED", 4)
    assert (
        w.sql(
            f"select status,version,revoked_at is not null from risk_tags where tenant_id='{T}' and id='{tag}'"
        )
        == "REVOKED|2|t"
    )
    assert (
        w.sql(
            f"select epoch from authority_epochs where tenant_id='{T}' and resource_type='TAG_SET' and resource_id='{entity}'"
        )
        == "1"
    )
    print(
        "PASS revoked report invalidates seeded verified tag and advances tag authority"
    )
    replay = submit(w, body, key)
    assert check(replay, 201) == dict(id=first, status="RECEIVED", version=1)
    assert replay.headers["Idempotency-Replayed"] == "true"
    assign(w, second, actor, token, peer)
    act(w, actor, second, "triage", 1, "SOURCE_CHECKED", other)
    check(w.call(f"/consents/{other_consent}/withdraw", key=uid(), tag='"1"'), 200)
    problem(submit(w, second_body, second_key), 403, "FORBIDDEN")
    act(w, reviewer, second, "verify", 2, "CORROBORATED", other, "STATE_CONFLICT")
    act(w, reviewer, second, "inconclusive", 2, "INSUFFICIENT")
    receipt(w, second, "INCONCLUSIVE", 3)
    assign(w, third, actor, token, peer)
    act(w, actor, third, "triage", 1, "NO_EVIDENCE")
    act(w, reviewer, third, "verify", 2, "CORROBORATED", expected="STATE_CONFLICT")
    act(w, reviewer, third, "reject", 2, "CONTRADICTED")
    receipt(w, third, "REJECTED", 3)
    act(w, reviewer, fourth, "revoke", 1, "SOURCE_REVOKED")
    receipt(w, fourth, "REVOKED", 2)
    notices = check(w.call("/me/notifications?limit=100"), 200)["items"]
    assert Counter(
        n["template_key"].removeprefix("REPORT_")
        for n in notices
        if n["template_key"].startswith("REPORT_")
    ) == Counter(
        RECEIVED=5, TRIAGED=3, VERIFIED=1, REJECTED=1, INCONCLUSIVE=1, REVOKED=2
    )
    assert payments(w) == before
    check_journal(w)
    print(
        "PASS G12 assigned case list, source checks, independent review, withdrawal, terminal revocation, original replay and unchanged payments"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with sandbox(tls=True) as wallet:
        exercise(wallet)
