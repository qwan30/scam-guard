"""G18 owner appeals, independent review and durable outcome delivery."""

import secrets

import psycopg

from run import check, check_journal, create, problem, send, simultaneous
from run_incidents import OTHER, analyst, payments
from run_notifications import dispatcher
from sandbox import T, U, sandbox, uid

PATH = "/appeals"
SELLER = U[:-1] + "2"


def grant(w, actor):
    w.sql(f"""insert into role_grants(tenant_id,id,user_id,role,scope,granted_at)
            values('{T}',gen_random_uuid(),'{actor}','REVIEWER','CASE_QUEUE',now())""")


def staff(w, actor, statement):
    return w.sql(f"""begin;
        set local role sentinel_wallet;
        set local app.tenant_id='{T}';
        set local app.user_id='{actor}';
        select {statement};
        commit;""")


def incident(w, payment):
    body = dict(transfer_ids=[payment["transfer_id"]], reason_code="SUSPECTED_SCAM")
    item = check(w.call("/incidents", body, key=uid()), 201)
    ref = item["id"]
    problem(w.call(PATH, request(ref), key=uid()), 409, "STATE_CONFLICT")
    actor, _ = analyst(w)
    grant(w, actor)
    for version, action in enumerate(("triage", "investigate", "record_outcome"), 1):
        proof = (
            f"'{payment['receipt_id']}','INCONCLUSIVE'" if version == 3 else "NULL,NULL"
        )
        result = staff(
            w,
            actor,
            f"""incident_act('{actor}',now()+interval '1 hour',
            '{ref}',{version},'{action}',{proof},'{secrets.token_hex(16)}')""",
        )
        assert result == "OK", result
    evidence = w.sql(
        f"select id from incident_outcomes where tenant_id='{T}' and incident_id='{ref}'"
    )
    assert evidence
    for reason in ("INCIDENT_OUTCOME_3", "INCIDENT_OUTCOME_5", "CONTEST_DECISION"):
        problem(w.call(PATH, request(ref, reason), key=uid()), 409, "STATE_CONFLICT")
    return ref, evidence, actor


def request(ref, reason="CONTEST_DECISION"):
    return dict(resource_ref=ref, reason_code=reason)


def submit(w, ref, reason):
    key = uid()
    body = request(ref, reason)

    def retry():
        return w.call(PATH, body, key=key)

    replies = simultaneous(8, lambda _: retry())
    item = check(replies[0], 201)
    assert item == dict(id=item["id"], status="SUBMITTED", version=1)
    assert sum(r.headers["Idempotency-Replayed"] == "false" for r in replies) == 1
    assert all(check(r, 201) == item and r.headers["ETag"] == '"1"' for r in replies)
    problem(w.call(PATH, body, key=uid()), 409, "STATE_CONFLICT")
    problem(
        w.call(PATH, body | {"reason_code": "OTHER"}, key=key),
        409,
        "IDEMPOTENCY_CONFLICT",
    )
    route = PATH + "/" + item["id"]
    assert check(w.call(route), 200) == item
    for token in [w.token(tenant=OTHER), w.token(user=SELLER)]:
        problem(w.call(route, token=token), 404, "RESOURCE_NOT_FOUND")
        problem(w.call(PATH, body, key=uid(), token=token), 404, "RESOURCE_NOT_FOUND")
    return item, retry


def exercise(w, dispatch, ref, proof, outcome, excluded, reason="CONTEST_DECISION"):
    item, retry = submit(w, ref, reason)
    if reason == "INCIDENT_OUTCOME_4":
        assert service(w, ref, 4, "close") == "OK"
        assert service(w, ref, 5, "reopen") == "STATE_CONFLICT"
    appeal = item["id"]
    route = PATH + "/" + appeal
    actor, token = analyst(w)
    peer, other = analyst(w)
    grant(w, actor)
    grant(w, peer)

    def act(action, version, who=actor, evidence=None):
        supplied = f"'{evidence}'" if evidence else "NULL"
        return staff(
            w,
            who,
            f"""appeal_act('{who}',now()+interval '1 hour',
             '{appeal}',{version},'{action}',{supplied},'INDEPENDENT_REVIEW','{secrets.token_hex(16)}')""",
        )

    for participant in {U, SELLER, excluded}:
        assert act("assign", 1, who=participant) == "RESOURCE_NOT_FOUND"
    assert act("assign", 1) == "OK"
    assert act("assign", 1) == "OK"
    assert check(w.call(route), 200) == dict(item, version=2, status="ASSIGNED")
    key = uid()

    def review(auth=token, tag='"2"', command=key, reason="BEGIN_REVIEW"):
        return w.call(
            route + "/reviews",
            dict(reason_code=reason),
            key=command,
            tag=tag,
            token=auth,
        )

    problem(review(auth=other), 404, "RESOURCE_NOT_FOUND")
    problem(review(tag=None), 428, "PRECONDITION_REQUIRED")
    problem(review(tag='"1"', command=uid()), 412, "VERSION_CONFLICT")
    replies = simultaneous(8, lambda _: review())
    reviewed = dict(item, version=3, status="UNDER_REVIEW")
    assert sum(r.headers["Idempotency-Replayed"] == "false" for r in replies) == 1
    assert all(
        check(r, 200) == reviewed and r.headers["ETag"] == '"3"' for r in replies
    )
    problem(review(command=uid()), 412, "VERSION_CONFLICT")
    problem(review(reason="OTHER"), 409, "IDEMPOTENCY_CONFLICT")
    assert act(outcome, 3, who=peer, evidence=proof) == "RESOURCE_NOT_FOUND"
    assert act(outcome, 3, evidence=uid()) == "STATE_CONFLICT"
    assert act(outcome, 3, evidence=proof) == "OK"
    assert act(outcome, 3, evidence=proof) == "OK"
    expected = {
        "uphold": "UPHELD",
        "overturn": "OVERTURNED",
        "inconclusive": "INCONCLUSIVE",
    }[outcome]
    assert check(w.call(route), 200) == dict(item, version=4, status=expected)
    assert check(review(), 200) == reviewed
    w.sql(
        f"update role_grants set revoked_at=now() where tenant_id='{T}' and user_id='{actor}' and role='REVIEWER'"
    )
    problem(review(), 403, "FORBIDDEN")
    if outcome == "overturn":
        w.sql(f"""create function reject_outcome() returns trigger language plpgsql as $$
            begin
              if exists (select from customer_notifications where tenant_id=NEW.tenant_id
                 and id=NEW.notification_id and resource_ref='{appeal}' and revision=4) then
                raise exception 'DELIVERY_UNAVAILABLE';
              end if;
              return NEW;
            end $$;
            create trigger reject_outcome before insert on notification_deliveries
            for each row execute function reject_outcome()""")
        dispatch()
        assert check(w.call(route), 200) == dict(item, version=4, status=expected)
        assert (
            w.sql(f"""select delivery_status from customer_notifications
            where tenant_id='{T}' and resource_ref='{appeal}' and revision=4""")
            == "FAILED"
        )
        w.sql(f"""drop trigger reject_outcome on notification_deliveries;
            update customer_notifications set next_attempt_at=clock_timestamp()
            where tenant_id='{T}' and resource_ref='{appeal}' and revision=4""")
    dispatch()
    dispatch()
    assert check(w.call(route), 200) == dict(item, version=5, status="NOTIFIED")
    assert check(retry(), 201) == item
    assert (
        w.sql(f"""select count(*) from customer_notifications where tenant_id='{T}'
             and resource_ref='{appeal}' and template='APPEAL_{expected}' and delivery_status='DELIVERED'""")
        == "1"
    )
    assert (
        w.sql(f"""select aggregate_version from outbox where tenant_id='{T}' and aggregate_id='{appeal}'
             and event_type='appeals.status.v1' order by aggregate_version""").splitlines()
        == ["1", "2", "3", "4", "5"]
    )
    print(
        f"PASS {expected} independent assignment, concurrent review, linked evidence, revoked replay and durable outcome notification"
    )
    return route, retry


def service(w, ref, version, action):
    login = f"sg_incident_{T}"
    password = secrets.token_hex(24)
    if action == "close":
        w.sql(
            f"""CREATE ROLE "{login}" LOGIN PASSWORD '{password}' IN ROLE sentinel_incident"""
        )
    else:
        w.sql(f"""ALTER ROLE "{login}" PASSWORD '{password}'""")
    with psycopg.connect(
        w.env["WALLET_DATABASE_URL"][5:],
        user=login,
        password=password,
        connect_timeout=5,
    ) as db:
        db.execute("SELECT set_config('app.tenant_id',%s,true)", (T,))
        return db.execute(
            "SELECT incident_service(%s,%s::bigint,%s,%s)",
            (ref, version, action, secrets.token_hex(16)),
        ).fetchone()[0]


def run(w):
    dispatch = dispatcher(w)
    denied = [create(w, 5).json() for _ in range(2)]
    assert all(x["state"] == "DENIED" for x in denied)
    paid = check(send(w, create(w)), 200)
    before = payments(w)
    problem(w.call(PATH, request(uid()), key=uid()), 404, "RESOURCE_NOT_FOUND")
    problem(
        w.call(PATH, request(paid["transfer_id"]), key=uid()), 409, "STATE_CONFLICT"
    )
    problem(
        w.call(PATH, request(uid()) | {"unexpected": True}, key=uid()),
        400,
        "MALFORMED_REQUEST",
    )
    grant(w, U)
    grant(w, SELLER)
    for item, outcome in zip(denied, ["uphold", "overturn"], strict=True):
        exercise(w, dispatch, item["transfer_id"], item["decision_id"], outcome, SELLER)
        assert (
            check(w.call("/transfers/" + item["transfer_id"]), 200)["state"] == "DENIED"
        )
    ref, evidence, author = incident(w, paid)
    route, retry = exercise(
        w, dispatch, ref, evidence, "inconclusive", author, "INCIDENT_OUTCOME_4"
    )
    assert check(w.call("/incidents/" + ref), 200)["status"] == "CLOSED"
    assert service(w, ref, 5, "reopen") == "OK"
    assert (
        staff(
            w,
            author,
            f"""incident_act('{author}',now()+interval '1 hour',
        '{ref}',6,'record_outcome','{paid["receipt_id"]}','INCONCLUSIVE','{secrets.token_hex(16)}')""",
        )
        == "OK"
    )
    problem(
        w.call(PATH, request(ref, "INCIDENT_OUTCOME_4"), key=uid()),
        409,
        "STATE_CONFLICT",
    )
    new_proof = w.sql(
        f"select id from incident_outcomes where incident_id='{ref}' and revision=7"
    )
    new_route, _ = exercise(
        w, dispatch, ref, new_proof, "inconclusive", author, "INCIDENT_OUTCOME_7"
    )
    assert new_route != route
    print(
        "PASS reopen fenced during active appeal, fresh outcome permits new independent review only"
    )
    w.sql(
        f"update role_grants set revoked_at=now() where tenant_id='{T}' and user_id='{U}' and role='CONSUMER'"
    )
    problem(w.call(route), 403, "FORBIDDEN")
    problem(retry(), 403, "FORBIDDEN")
    assert payments(w) == before
    assert w.sql(f"select count(*) from appeals where tenant_id='{T}'") == "4"
    print(
        "PASS denied transfers remain terminal, independent incident appeal, owner revocation and unchanged journal"
    )
    check_journal(w)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with sandbox() as wallet:
        run(wallet)
