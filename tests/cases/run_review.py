import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path("tests/cases").resolve()))
from run_cases import analyst, check, create, sandbox, uid, T
from run import send, path, check_journal


def run(w):
    author, token = analyst(w)
    reviewer, peer = analyst(w)
    w.sql(f"""insert into role_grants(tenant_id,id,user_id,role,scope,granted_at)
              values('{T}',gen_random_uuid(),'{reviewer}','REVIEWER','CASE_QUEUE',now()),
                    ('{T}',gen_random_uuid(),'{author}','REVIEWER','CASE_QUEUE',now())""")
    shared_case(w, author, token, peer)
    for scenario in (
        "RELEASE",
        "DENY",
        "REQUEST_MORE",
        "CANCEL",
        "RACE",
        "STALE",
        "EXPIRED",
        "FUNDS",
    ):
        exercise(w, author, token, peer, scenario)
    check_journal(w)


def shared_case(w, author, token, peer):
    held = [create(w, 4) for _ in range(2)]
    first, second = [r.json()["transfer_id"] for r in held]
    cid = w.sql(f"select case_id from review_requests where intent_id='{first}'")
    w.sql(f"""begin;
        update cases set status='DISMISSED' where id=(select case_id from review_requests where intent_id='{second}');
        update case_intents set case_id='{cid}' where intent_id='{second}';
        update review_requests set case_id='{cid}' where intent_id='{second}';
        commit;""")
    base = "/cases/" + cid
    check(
        w.call(
            base + "/assign", {"assignee_id": author}, key=uid(), tag='"1"', token=token
        ),
        200,
    )
    requests = check(w.call(base + "/review-requests", token=token), 200)["items"]
    assert len(requests) == 2
    for review in requests:
        rid = review["id"]
        data = dict(
            review_request_id=rid,
            reason_code="MANUAL_REVIEW",
            disposition="RELEASE" if review["intent_id"] == first else "DENY",
        )
        check(
            w.call(
                "/review-requests/" + rid + "/proposals",
                data,
                key=uid(),
                tag=f'"{review["version"]}"',
                token=token,
            ),
            200,
        )

    def guard_handover():
        attempt = w.call(
            base + "/assign", {"assignee_id": author}, key=uid(), tag='"2"', token=token
        )
        assert check(attempt, 409)["error_code"] == "STATE_CONFLICT"

    guard_handover()
    first_page = w.call("/review-requests?limit=1", token=peer)
    pending = check(first_page, 200)
    assert pending["has_more"]
    next_page = w.call(
        "/review-requests?limit=1&cursor=" + pending["next_cursor"], token=peer
    )
    following = check(next_page, 200)
    assert first_page.headers["ETag"] != next_page.headers["ETag"]
    both = pending["items"] + following["items"]
    assert {item["intent_id"] for item in both} == {first, second}
    for item in sorted(both, key=lambda item: item["intent_id"] != first):
        rid = item["id"]
        data = dict(
            review_request_id=rid,
            reason_code="REVIEWED",
            proposal_hash=item["proposal_hash"],
        )
        check(
            w.call(
                "/review-requests/" + rid + "/approvals",
                data,
                key=uid(),
                tag=f'"{item["version"]}"',
                token=peer,
            ),
            200,
        )
        if item["intent_id"] == first:
            assert check(w.call(path(held[1])), 200)["state"] == "HELD"
    assert check(w.call(path(held[1])), 200)["state"] == "DENIED"
    guard_handover()
    ready = w.call(path(held[0]))
    assert check(ready, 200)["state"] == "ALLOW_READY"
    check(send(w, ready), 200)
    print(
        "PASS independent shared-case release and denial with paginated reviewer inbox"
    )


def exercise(w, author, token, peer, scenario):
    disposition = (
        "RELEASE"
        if scenario in ("CANCEL", "RACE", "STALE", "EXPIRED", "FUNDS")
        else scenario
    )
    held = create(w, 4, amount=6000000 if scenario == "FUNDS" else 5000)
    case = next(
        c
        for c in check(w.call("/cases", token=token), 200)["items"]
        if c["status"] == "OPEN"
    )
    base = "/cases/" + case["id"]
    check(
        w.call(
            base + "/assign", {"assignee_id": author}, key=uid(), tag='"1"', token=token
        ),
        200,
    )
    reviews = check(w.call(base + "/review-requests", token=token), 200)
    current = reviews["items"][0]
    assert current["intent_id"] == held.json()["transfer_id"]
    rid = current["id"]
    route = "/review-requests/" + rid
    proposal = dict(
        review_request_id=rid, reason_code="IDENTITY_VERIFIED", disposition=disposition
    )

    def submit(url, body, auth, version, key=None):
        return w.call(url, body, key=key or uid(), tag=f'"{version}"', token=auth)

    key = uid()
    proposed = check(
        submit(route + "/proposals", proposal, token, current["version"], key), 200
    )
    assert proposed["status"] == "PROPOSED"
    assert (
        check(
            submit(base + "/dispositions", proposal, token, current["version"], key),
            200,
        )
        == proposed
    )
    inbox = check(w.call("/review-requests", token=peer), 200)
    pending = check(w.call(route, token=peer), 200)
    assert inbox["items"] == [pending] and pending["disposition"] == disposition
    approval = dict(
        review_request_id=rid,
        proposal_hash=pending["proposal_hash"],
        reason_code="INDEPENDENT_CHECK",
    )
    v = pending["version"]
    assert submit(route + "/approvals", approval, token, v).status_code in (403, 404)
    failed_key = uid()
    invalid = dict(approval, proposal_hash="0" * 64)
    failed = submit(route + "/approvals", invalid, peer, v, failed_key)
    assert check(failed, 409)["error_code"] == "STATE_CONFLICT"
    replay = submit(route + "/approvals", invalid, peer, v, failed_key)
    assert replay.headers.get("Idempotency-Replayed") == "true", replay.text
    assert (
        check(submit(route + "/approvals", approval, peer, v, failed_key), 409)[
            "error_code"
        ]
        == "IDEMPOTENCY_CONFLICT"
    )
    assert submit(route + "/approvals", approval, peer, v - 1).status_code == 412
    assert check(w.call(path(held)), 200)["state"] == "HELD"
    key = uid()
    if scenario in ("STALE", "EXPIRED"):
        if scenario == "STALE":
            w.sql(
                f"update authority_epochs set epoch=epoch+1 where tenant_id='{T}' and resource_type='POLICY'"
            )
            expected, code = 409, "REEVALUATION_REQUIRED"
        else:
            w.sql(
                f"update review_requests set expires_at=clock_timestamp() - interval '1 second' where id='{rid}'"
            )
            expected, code = 410, "RESOURCE_EXPIRED"
        assert w.call(route, token=peer).status_code == 404
        assert (
            check(submit(route + "/approvals", approval, peer, v), expected)[
                "error_code"
            ]
            == code
        )
        assert (
            w.sql(f"select count(*) from review_grants where request_id='{rid}'") == "0"
        )
        print("PASS", scenario, "approval denied")
        return
    if scenario == "RACE":
        with ThreadPoolExecutor(2) as pool:
            cancel = pool.submit(send, w, held, "cancel")
            approve = pool.submit(submit, route + "/approvals", approval, peer, v)
            cancelled = cancel.result()
            reviewed = approve.result()
        state = check(w.call(path(held)), 200)["state"]
        assert sorted([cancelled.status_code, reviewed.status_code]) in (
            [200, 412],
            [200, 409],
            [200, 404],
        ), (cancelled.text, reviewed.text)
        assert state == ("CANCELLED" if cancelled.ok else "ALLOW_READY")
        assert w.sql(
            f"select count(*) from review_grants where request_id='{rid}' and status='ISSUED'"
        ) == ("1" if reviewed.ok else "0")
        print("PASS concurrent cancellation vs independent approval", state)
        return
    if scenario == "CANCEL":
        assert check(send(w, held, "cancel"), 200)["state"] == "CANCELLED"
        assert submit(route + "/approvals", approval, peer, v).status_code in (
            404,
            409,
            412,
        )
        assert check(w.call(path(held)), 200)["state"] == "CANCELLED"
        assert (
            w.sql(f"select count(*) from review_grants where request_id='{rid}'") == "0"
        )
        print("PASS cancellation fences approval")
        return
    approved = check(submit(base + "/approvals", approval, peer, v, key), 200)
    if scenario in ("DENY", "REQUEST_MORE"):
        assert (
            w.sql(f"select count(*) from review_grants where request_id='{rid}'") == "0"
        )
        outcome = check(w.call(path(held)), 200)
        if scenario == "DENY":
            assert outcome["state"] == "DENIED" and approved["status"] == "APPROVED"
        else:
            assert outcome["state"] == "HELD" and approved["status"] == "REJECTED"
            updated = check(w.call(base + "/review-requests", token=token), 200)
            fresh = [i for i in updated["items"] if i["status"] == "OPEN"]
            assert (
                len(fresh) == 1
                and fresh[0]["id"] != rid
                and fresh[0]["expires_at"] == current["expires_at"]
            )
        print("PASS", scenario, "without release grant")
        return
    assert approved["status"] == "APPROVED"
    assert send(w, held, "cancel").status_code == 412
    assert (
        w.sql(
            f"select state from transfer_intents where id='{held.json()['transfer_id']}'"
        )
        == "EVALUATING"
    )
    assert (
        w.sql(f"""select g.expires_at<=least(r.updated_at+interval '120 seconds',r.expires_at,i.hold_deadline,i.expires_at)
       from review_grants g join review_requests r on (g.tenant_id,g.request_id)=(r.tenant_id,r.id)
       join transfer_intents i on (g.tenant_id,g.intent_id)=(i.tenant_id,i.id)
       where g.request_id='{rid}'""")
        == "t"
    ), "grant lifetime exceeds review policy"
    released = w.call(path(held))
    assert check(released, 200)["state"] == "ALLOW_READY"
    assert check(submit(route + "/approvals", approval, peer, v, key), 200) == approved
    assert (
        w.sql(f"select status from review_grants where request_id='{rid}'") == "ISSUED"
    )
    if scenario == "FUNDS":
        check(send(w, create(w, 1, amount=6000000)), 200)
        failed = check(send(w, released), 422)
        assert failed["error_code"] == "INSUFFICIENT_FUNDS_AFTER_REVIEW"
        assert (
            w.sql(
                f"select count(*) from ledger_postings where transfer_id='{held.json()['transfer_id']}'"
            )
            == "0"
        )
        assert (
            w.sql(f"select status from review_grants where request_id='{rid}'")
            == "REVOKED"
        )
        print("PASS available funds rechecked after human approval")
        return
    check(send(w, released), 200)
    assert (
        w.sql(f"select status from review_grants where request_id='{rid}'")
        == "CONSUMED"
    )
    check_journal(w)
    print(
        "PASS scoped human proposal, independent approval, fresh evaluation, confirmation and consumption"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    with sandbox() as wallet:
        run(wallet)
