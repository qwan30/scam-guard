import hashlib
import json
import random
import re
import time
import requests
import yaml
from copy import copy
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit
from pathlib import Path
from datetime import datetime
from jsonschema import Draft202012Validator, FormatChecker
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from sandbox import DockerUnavailable, PAYER, T, U, sandbox, uid

OPENAPI = yaml.safe_load(
    (Path(__file__).resolve().parents[2] / "contracts/openapi/openapi.yaml").read_text(
        encoding="utf8"
    )
)


def transfer(n=1, amount=5000, payer_account=None):
    recipient = (
        f"60000000-0000-4000-8000-{n:012d}"
        if n >= 101
        else f"40000000-0000-4000-8000-{n:012d}"
    )
    return dict(
        payer_account_id=payer_account or PAYER,
        recipient_id=recipient,
        amount_minor=amount,
        currency="VND",
        client_reference=uid(),
    )


def check(response, status):
    assert response.status_code == status, (response.status_code, response.text[:530])
    route = urlsplit(response.url).path.removeprefix("/api/v1")
    route = re.sub(
        r"/(transfers|cases|risk/decisions|review-requests|consents|me/notifications|incidents|appeals|reports|scam-checks|deletion-requests|evidence-requests)/[0-9a-f-]{36}",
        r"/\1/{id}",
        route,
    )
    operation = OPENAPI["paths"][route][response.request.method.lower()]
    spec = (
        OPENAPI["components"]["responses"]["Error"]
        if status >= 400
        else operation["responses"][str(status)]
    )
    media = response.headers["Content-Type"].partition(";")[0]
    schema = spec["content"][media]["schema"]
    data = response.json()
    Draft202012Validator(
        {"components": OPENAPI["components"], **schema}, format_checker=FormatChecker()
    ).validate(data)
    for name, header in spec.get("headers", {}).items():
        if header.get("required") or name in response.headers:
            value = response.headers[name]
            if header["schema"].get("type") in ("integer", "boolean"):
                value = json.loads(value)
            Draft202012Validator(header["schema"]).validate(value)
    return data


def problem(r, status, code):
    assert check(r, status)["error_code"] == code, r.text


def path(r):
    return "/transfers/" + r.json()["transfer_id"]


def create(w, n=1, amount=5000):
    r = w.call("/transfers", transfer(n, amount), key=uid())
    check(r, 201)
    return r


def control(r):
    data = r.json()
    return dict(
        decision_id=data["decision_id"],
        intent_version=data["intent_version"],
        nonce=r.headers["X-Control-Nonce"],
    )


def send(w, r, op="confirm", body=None, key=None, tag=None, token=None):
    if body is None and op == "confirm":
        body = control(r)
    return w.call(
        path(r) + "/" + op,
        body,
        key=key or uid(),
        tag=tag or r.headers["ETag"],
        token=token,
    )


def simultaneous(n, work):
    gate = Barrier(n, timeout=20)

    def start(i):
        gate.wait()
        return work(i)

    with ThreadPoolExecutor(n) as pool:
        return list(pool.map(start, range(n)))


def races(w):
    key, body = uid(), transfer()

    def submit():
        return w.call("/transfers", body, key=key)

    responses = simultaneous(32, lambda _: submit())
    assert (
        sum(r.headers.get("Idempotency-Replayed") == "false" for r in responses) == 1
    ), [r.status_code for r in responses]
    for r in responses:
        if r.status_code == 409:
            problem(r, 409, "OPERATION_IN_PROGRESS")
        else:
            check(r, 201)
    first = submit()
    data = check(first, 201)
    assert all(r.json() == data for r in responses if r.status_code == 201)
    problem(
        w.call("/transfers", body | {"amount_minor": 87}, key=key),
        409,
        "IDEMPOTENCY_CONFLICT",
    )
    other = uid()
    problem(
        w.call("/transfers", body | {"amount_minor": 88}, key=other),
        409,
        "CLIENT_REFERENCE_CONFLICT",
    )
    assert check(w.call("/transfers", body, key=uid()), 201) == data
    assert (
        check(
            w.call("/transfers", body, key=key, token=w.token(tenant=T[:-1] + "2")), 201
        )["transfer_id"]
        != data["transfer_id"]
    )
    problem(
        w.call(path(first), token=w.token(tenant=T[:-1] + "2")),
        404,
        "RESOURCE_NOT_FOUND",
    )
    problem(
        w.call(path(first), token=w.token(user=U[:-1] + "2")), 404, "RESOURCE_NOT_FOUND"
    )
    confirm_key = uid()
    replies = simultaneous(32, lambda _: send(w, first, key=confirm_key))
    receipt = check(replies[0], 200)
    assert sum(r.headers["Idempotency-Replayed"] == "false" for r in replies) == 1
    assert all(check(r, 200) == receipt for r in replies)
    assert check(submit(), 201) == data
    assert check(w.call(path(first)), 200) == receipt
    problem(send(w, first, key=confirm_key, tag='"1"'), 409, "IDEMPOTENCY_CONFLICT")
    problem(send(w, first), 412, "VERSION_CONFLICT")
    assert (
        w.sql(
            f"select count(*) from ledger_postings where transfer_id='{data['transfer_id']}'"
        )
        == "1"
    )
    for table, predicate, expected, code in [
        ("role_grants", f"user_id='{U}'", 403, "FORBIDDEN"),
        ("wallet_sessions", f"id='{U}'", 401, "AUTHENTICATION_REQUIRED"),
    ]:
        w.sql(
            f"update {table} set revoked_at=clock_timestamp() where tenant_id='{T}' and {predicate}"
        )
        problem(send(w, first, key=confirm_key), expected, code)
        w.sql(
            f"update {table} set revoked_at=null where tenant_id='{T}' and {predicate}"
        )
    print(
        "PASS 32 concurrent creates and confirms, reference and key replay, tenant, ACL, session fences"
    )
    return first, confirm_key, receipt


def actions(w):
    for n, status in [(2, "OK"), (3, "OK"), (7, "DEGRADED")]:
        r = create(w, n)
        assert r.json()["operational_status"] == status
        problem(send(w, r), 422, "CONTROL_INCOMPLETE")
        body = control(r)
        if n == 3:
            op = "step-up"
            body.update(challenge_id=body["decision_id"], response_ref=uid())
            problem(send(w, r, op, body), 422, "CONTROL_INCOMPLETE")
            proof = hashlib.sha256(body["response_ref"].encode()).hexdigest()
            w.sql(f"""insert into wallet_proofs(tenant_id,proof_digest,session_id,decision_id,expires_at)
                     values('{T}','{proof}','{U}','{body["decision_id"]}',clock_timestamp()+interval '1 minute')""")
        else:
            op = "warning-acknowledgements"
            body.update(acknowledged=True)
        key = uid()
        completed = send(w, r, op, body, key)
        completion = check(completed, 200)
        assert check(send(w, r, op, body, key), 200) == completion
        assert completed.headers["X-Control-Nonce"] != r.headers["X-Control-Nonce"]
        current = w.call(path(r))
        assert check(current, 200)["allowed_actions"][0] == "CONFIRM"
        problem(send(w, current, body=control(r)), 422, "CONTROL_INCOMPLETE")
        problem(send(w, current), 422, "CONTROL_INCOMPLETE")
        confirm = control(current) | {"completion_ids": [completion["completion_id"]]}
        assert check(send(w, current, body=confirm), 200)["state"] == "POSTED"
    for n, state, status in [
        (4, "HELD", "OK"),
        (5, "DENIED", "OK"),
        (6, "RETRY_REQUIRED", "RETRY_REQUIRED"),
        (8, "RETRY_REQUIRED", "UNAVAILABLE"),
    ]:
        r = create(w, n)
        assert (r.json()["state"], r.json()["operational_status"]) == (state, status), (
            r.text
        )
        assert "X-Control-Nonce" not in r.headers
        problem(
            send(
                w,
                r,
                body=dict(
                    decision_id=r.json()["decision_id"],
                    intent_version=1,
                    nonce="unused",
                ),
            ),
            409,
            "STATE_CONFLICT",
        )
        if n != 5:
            assert check(send(w, r, "cancel"), 200)["state"] == "CANCELLED"
    r = create(w)
    check(send(w, r, "reevaluate"), 202)
    newer = check(w.call(path(r)), 200)
    assert newer["decision_id"] != r.json()["decision_id"]
    problem(send(w, r), 412, "VERSION_CONFLICT")
    print(
        "PASS ALLOW WARN STEP_UP HOLD DENY DEGRADED RETRY UNAVAILABLE, controls, supersession"
    )


def release(w, held):
    script = Path(__file__).with_name("review.sql").read_text()
    substitutions = dict(
        tenant=T,
        payer=U,
        intent=held.json()["transfer_id"],
        analyst=uid(),
        reviewer=uid(),
        grant=uid(),
    )
    for name, value in substitutions.items():
        script = script.replace(f":'{name}'", f"'{value}'")
    w.sql(script)
    released = w.call(path(held))
    assert check(released, 200)["state"] == "ALLOW_READY", released.text
    assert (
        w.sql(f"select status from review_grants where id='{substitutions['grant']}'")
        == "ISSUED"
    )
    return released


def expired_lease(w):
    body, key = transfer(), uid()
    w.sql("""
        create function expire_first_lease() returns trigger language plpgsql as $$
        begin
            new.lease_until := clock_timestamp() - interval '1 second';
            return new;
        end $$;
        create trigger expire_lease before insert on idempotency_keys
        for each row execute function expire_first_lease()
        """)
    stale = w.call("/transfers", body, key=key)
    w.sql("drop trigger expire_lease on idempotency_keys")
    problem(stale, 409, "OPERATION_IN_PROGRESS")
    intent = stale.json()["operation_ref"]
    assert (
        w.sql(f"select state from transfer_intents where id='{intent}'") == "EVALUATING"
    )
    recovered = check(w.call("/transfers", body, key=key), 201)
    assert recovered["transfer_id"] == intent
    assert check(w.call("/transfers", body, key=key), 201) == recovered
    assert (
        w.sql(
            f"select fence_token from idempotency_keys where wallet_target='{intent}' and state='DONE'"
        )
        == "2"
    )
    print("PASS expired lease, fenced stale writer and same-intent recovery")


def boundaries(w):
    w.sql("""
        create function change_during_evaluation() returns trigger language plpgsql security definer as $$
        begin
            update authority_epochs set epoch=epoch+1 where tenant_id=new.tenant_id and resource_type='POLICY';
            return new;
        end $$;
        create constraint trigger change_policy after insert on transfer_intents
        deferrable initially deferred for each row execute function change_during_evaluation()
        """)
    stale = w.call("/transfers", transfer(), key=uid())
    w.sql("drop trigger change_policy on transfer_intents")
    assert check(stale, 201)["state"] == "RETRY_REQUIRED"
    recovered = w.call(path(stale))
    assert check(recovered, 200)["action"] is None
    check(send(w, recovered, "reevaluate"), 202)
    assert check(w.call(path(stale)), 200)["state"] == "ALLOW_READY"
    problem(
        w.call("/transfers", transfer() | {"currency": "USD"}, key=uid()),
        422,
        "INVALID_AMOUNT",
    )
    problem(
        w.call("/transfers", transfer(amount=2**53), key=uid()), 422, "INVALID_AMOUNT"
    )
    problem(
        w.call("/transfers", transfer() | {"recipient_id": uid()}, key=uid()),
        422,
        "INVALID_RECIPIENT",
    )
    problem(
        w.call("/transfers", transfer() | {"payer_account_id": uid()}, key=uid()),
        404,
        "RESOURCE_NOT_FOUND",
    )
    r = create(w)
    w.sql(
        f"update authority_epochs set epoch=epoch+1 where tenant_id='{T}' and resource_type='POLICY'"
    )
    problem(send(w, r), 409, "REEVALUATION_REQUIRED")
    assert check(w.call(path(r)), 200)["state"] == "RETRY_REQUIRED"
    r = create(w)
    w.sql(
        f"update transfer_intents set state_version=state_version+1,expires_at=now() where id='{r.json()['transfer_id']}'"
    )
    assert check(w.call(path(r)), 200)["state"] == "EXPIRED"
    held = create(w, 4)
    problem(send(w, held, "reevaluate"), 409, "STATE_CONFLICT")
    approved = release(w, held)
    assert check(send(w, approved), 200)["state"] == "POSTED"
    assert (
        w.sql(
            f"select status from review_grants where intent_id='{held.json()['transfer_id']}'"
        )
        == "CONSUMED"
    )
    detached = release(w, create(w, 4))
    w.sql(
        f"update case_intents set active=false where intent_id='{detached.json()['transfer_id']}'"
    )
    problem(send(w, detached), 409, "REEVALUATION_REQUIRED")
    revoked = release(w, create(w, 4))
    w.sql(
        f"update review_grants set status='REVOKED' where intent_id='{revoked.json()['transfer_id']}'"
    )
    problem(send(w, revoked), 409, "REEVALUATION_REQUIRED")
    print(
        "PASS amount and ownership, expiry, authority change, scoped review release and revocation"
    )


def missing_snapshot(w):
    checks = Path(__file__).with_name("invariants.sql").read_text()
    w.sql(checks)
    try:
        w.sql(f"""
            BEGIN;
            DELETE FROM account_balance_snapshots
            WHERE tenant_id='{T}' AND account_id='{PAYER}';
            {checks}
            ROLLBACK;
        """)
    except AssertionError as error:
        assert "account balance invariant failed" in str(error), error
    else:
        raise AssertionError("missing snapshot accepted")
    print("PASS missing snapshot rejected")


def check_journal(w):
    w.sql(Path(__file__).with_name("invariants.sql").read_text())
    events = w.sql("select row_to_json(o) from outbox o")
    topics = json.loads(Path("contracts/events/topics.json").read_bytes())
    for line in events.splitlines():
        row = json.loads(line)
        schema = json.loads(
            Path(f"contracts/events/{row['event_type']}.schema.json").read_bytes()
        )
        event = {k: row[k] for k in schema["required"]}
        for key in ("occurred_at", "available_at"):
            event[key] = (
                datetime.fromisoformat(row[key]).isoformat().replace("+00:00", "Z")
            )
        Draft202012Validator(schema, format_checker=FormatChecker()).validate(event)
        assert json.loads(row["partition_key"]) == [
            event[k] if k in event else event["payload"][k]
            for k in topics[event["event_type"]]["key"]
        ]
    print(
        "PASS ledger, snapshots, contiguous sequences, authorizations, audit, receipts and outbox schemas"
    )


def competition(w):
    incoming = release(w, create(w, 4, amount=6000000))
    candidates = [create(w, 1, amount=6000000) for _ in range(2)]
    results = simultaneous(2, lambda n: send(w, candidates[n]))
    assert sorted(r.status_code for r in results) == [200, 422], [
        r.text for r in results
    ]
    problem(next(r for r in results if r.status_code == 422), 422, "INSUFFICIENT_FUNDS")
    denied_key = uid()
    problem(send(w, incoming, key=denied_key), 422, "INSUFFICIENT_FUNDS_AFTER_REVIEW")
    repeated = send(w, incoming, key=denied_key)
    problem(repeated, 422, "INSUFFICIENT_FUNDS_AFTER_REVIEW")
    assert repeated.headers["Idempotency-Replayed"] == "true"
    assert check(w.call(path(incoming)), 200)["state"] == "RETRY_REQUIRED"
    for _ in range(4):
        transfer_request = create(w)
        result = simultaneous(
            2, lambda n: send(w, transfer_request, ["confirm", "cancel"][n])
        )
        assert sorted(r.status_code for r in result) == [200, 412], [
            r.text for r in result
        ]
    print(
        "PASS competing debits, changed funds after review, concurrent cancellation vs confirmation"
    )


def lose_confirmation(w, pending, key):
    upstream = []
    endpoint = path(pending) + "/confirm"

    class DropReply(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.path == "/api/v1" + endpoint
            body = self.rfile.read(int(self.headers["Content-Length"]))
            headers = {k: v for k, v in self.headers.items() if k.lower() != "host"}
            upstream.append(
                requests.post(w.url + endpoint, data=body, headers=headers, timeout=20)
            )
            self.close_connection = True

    with (
        HTTPServer(("127.0.0.1", 0), DropReply) as relay,
        ThreadPoolExecutor(1) as pool,
    ):
        relay.timeout = 10
        client = copy(w)
        client.url = f"http://127.0.0.1:{relay.server_port}/api/v1"
        task = pool.submit(relay.handle_request)
        try:
            send(client, pending, key=key)
        except requests.ConnectionError:
            pass
        else:
            raise AssertionError("client unexpectedly received a reply")
        task.result(timeout=25)
    assert len(upstream) == 1
    assert upstream[0].headers["Idempotency-Replayed"] == "false"
    return check(upstream[0], 200)


def crash(w):
    pending = create(w)
    k = uid()
    w.sql("""create function pause_before_commit() returns trigger language plpgsql as $$
        begin perform pg_sleep(9); return new; end $$;
        create trigger before_commit_probe after insert on ledger_postings
        for each row execute function pause_before_commit()""")
    with ThreadPoolExecutor(1) as pool:
        request = pool.submit(send, w, pending, key=k)
        for _ in range(40):
            if (
                w.sql(
                    "select count(*) from pg_stat_activity where wait_event='PgSleep' and usename='sandbox_api'"
                )
                == "1"
            ):
                break
            time.sleep(0.05)
        else:
            raise AssertionError("transaction probe not reached")
        w.stop()
        assert isinstance(request.exception(timeout=10), requests.ConnectionError)
    w.sql("drop trigger before_commit_probe on ledger_postings")
    assert (
        w.sql(
            f"select count(*) from ledger_postings where transfer_id='{pending.json()['transfer_id']}'"
        )
        == "0"
    )
    w.start()
    assert check(w.call(path(pending)), 200)["state"] == "ALLOW_READY"
    committed = lose_confirmation(w, pending, k)
    postings = f"select id from ledger_postings where transfer_id='{pending.json()['transfer_id']}'"
    assert w.sql(postings) == committed["receipt_id"]
    w.stop()
    w.start()
    replay = send(w, pending, key=k)
    assert check(replay, 200) == committed == check(w.call(path(pending)), 200)
    assert w.sql(postings) == committed["receipt_id"]
    assert replay.headers["Idempotency-Replayed"] == "true"
    print(
        "PASS JVM crash before commit, lost reply after commit, restart and one posting"
    )


def model_sequences(w):
    rng = random.Random(93455)
    balance = check(w.call("/wallet/accounts"), 200)["items"][0]["balance_minor"]
    for amount in [1, 250000, *[rng.randrange(1, 90000) for _ in range(8)]]:
        r = create(w, 1, amount)
        original = control(r)
        if rng.choice([False, True]):
            check(send(w, r, "reevaluate"), 202)
            r = w.call(path(r))
            check(r, 200)
            problem(send(w, r, body=original), 412, "VERSION_CONFLICT")
        cancelled = rng.choice([False, True])
        op = "cancel" if cancelled else "confirm"
        k = uid()
        result = send(w, r, op, key=k)
        expected = "CANCELLED" if cancelled else "POSTED"
        assert check(result, 200)["state"] == expected
        assert check(send(w, r, op, key=k), 200) == result.json()
        problem(send(w, r), 412, "VERSION_CONFLICT")
        assert check(w.call(path(r)), 200) == result.json()
        balance -= 0 if cancelled else amount
        assert (
            check(w.call("/wallet/accounts"), 200)["items"][0]["balance_minor"]
            == balance
        )
    print("PASS seeded model transitions, replay and balances")


def expired_replay(w):
    body = transfer()
    k = uid()
    created = check(w.call("/transfers", body, key=k), 201)
    # Advance one synthetic record on a private database. Production roles cannot update completed claims.
    w.sql(f"""
        begin;
        alter table idempotency_keys disable trigger protect_claim;
        update idempotency_keys set completed_at=now()-interval '8 days', replay_until=now()-interval '1 day'
          where tenant_id='{T}' and client_reference='{body["client_reference"]}';
        alter table idempotency_keys enable trigger protect_claim;
        commit;
        """)
    for key in (k, uid()):
        replay = w.call("/transfers", body, key=key)
        problem(replay, 410, "IDEMPOTENCY_REPLAY_EXPIRED")
        assert replay.json()["operation_ref"] == created["transfer_id"]
    problem(
        w.call("/transfers", body | {"amount_minor": 1}, key=k),
        409,
        "IDEMPOTENCY_CONFLICT",
    )
    print("PASS seven-day financial tombstone and changed fingerprint")


def run(w):
    missing_snapshot(w)
    check(w.call("/me"), 200)
    check(w.call("/wallet/accounts"), 200)
    first, key, receipt = races(w)
    actions(w)
    page = check(w.call("/wallet/transactions?limit=1"), 200)
    assert page["has_more"]
    check(w.call("/wallet/transactions?limit=1&cursor=" + page["next_cursor"]), 200)
    problem(
        w.call("/wallet/accounts?cursor=" + page["next_cursor"]),
        400,
        "MALFORMED_REQUEST",
    )
    expired_lease(w)
    boundaries(w)
    expired_replay(w)
    model_sequences(w)
    competition(w)
    check_journal(w)
    crash(w)
    check_journal(w)
    assert check(send(w, first, key=key), 200) == receipt
    print("PASS restart, pagination, receipt replay")


def main():
    if not __debug__:
        raise SystemExit("Enable assertions")
    try:
        with sandbox() as wallet:
            run(wallet)
    except DockerUnavailable as failure:
        raise SystemExit(str(failure)) from None


if __name__ == "__main__":
    main()
