import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path("tests/wallet").resolve()))
from run import check_journal, create, check, uid, sandbox, T


def analyst(w):
    actor = uid()
    w.sql(f"""
    INSERT INTO users(tenant_id,id,external_subject,status) VALUES('{T}','{actor}','{actor}','ACTIVE');
    INSERT INTO wallet_sessions VALUES('{T}','{actor}','{actor}',now()+interval '1 hour',NULL);
    INSERT INTO role_grants(tenant_id,id,user_id,role,scope,granted_at)
    VALUES('{T}',gen_random_uuid(),'{actor}','ANALYST','CASE_QUEUE',now());
    """)
    return actor, w.token(user=actor)


def run(w):
    actor, token = analyst(w)
    other, peer = analyst(w)
    for _ in range(2):
        assert create(w, 4).json()["state"] == "HELD"
    assert w.call("/cases").status_code == 403
    first_page = w.call("/cases?limit=1", token=token)
    page = check(first_page, 200)
    assert page["has_more"]
    case = page["items"][0]
    next_page = w.call("/cases?limit=1&cursor=" + page["next_cursor"], token=token)
    second = check(next_page, 200)
    assert first_page.headers["ETag"] != next_page.headers["ETag"]
    assert second["items"][0]["id"] != case["id"] and not second["has_more"]
    path = "/cases/" + case["id"]
    assert w.call(path + "/intents", token=token).status_code == 404
    key = uid()

    def assign(k):
        return w.call(
            path + "/assign", {"assignee_id": actor}, key=k, tag='"1"', token=token
        )

    first = check(assign(key), 200)
    assert first["assignee_id"] == actor and first["version"] == 2
    assert check(assign(key), 200) == first
    assert assign(uid()).status_code == 412
    assert check(w.call(path, token=token), 200) == first
    links = check(w.call(path + "/intents", token=token), 200)
    assert len(links["items"]) == 1 and links["items"][0]["role"] == "HOLD_REVIEW"
    cid = case["id"]
    assert (
        w.sql(
            f"select count(*) from audit_log where resource_ref='{cid}' and action='CASE_ASSIGNED'"
        )
        == "1"
    )
    assert (
        w.sql(f"select case_revision from review_requests where case_id='{cid}'") == "2"
    )
    assert w.call(path, token=peer).status_code == 404
    assert w.call("/cases?cursor=" + page["next_cursor"], token=peer).status_code == 400

    def take(args):
        user, auth = args
        return w.call(
            "/cases/" + second["items"][0]["id"] + "/assign",
            {"assignee_id": user},
            key=uid(),
            tag='"1"',
            token=auth,
        )

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(take, [(actor, token), (other, peer)]))
    assert sorted(r.status_code for r in results) == [200, 404]
    moved = check(
        w.call(
            path + "/assign", {"assignee_id": other}, key=uid(), tag='"2"', token=token
        ),
        200,
    )
    assert moved["version"] == 3 and moved["assignee_id"] == other
    assert check(w.call(path, token=peer), 200) == moved
    queue = check(w.call("/cases", token=peer), 200)
    assert next(item for item in queue["items"] if item["id"] == cid) == moved
    assert [item["status"] for item in moved["timeline"]] == [
        "OPEN",
        "ASSIGNED",
        "ASSIGNED",
    ]
    assert assign(key).status_code == 404
    assert w.call(path + "/intents", token=token).status_code == 404
    check_journal(w)
    w.sql(f"UPDATE role_grants SET revoked_at=now() WHERE user_id='{actor}'")
    assert w.call(path, token=token).status_code == 403
    assert assign(key).status_code == 403
    print(
        "PASS actual HOLD queue, cursor, assignment, replay, stale version, intent scope and role withdrawal"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    with sandbox() as wallet:
        run(wallet)
