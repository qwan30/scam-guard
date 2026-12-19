import sys
from pathlib import Path

sys.path.insert(0, str(Path("tests/cases").resolve()))
from run_cases import analyst, check, create, sandbox, uid, T


def run(w):
    author, token = analyst(w)
    reviewer, peer = analyst(w)
    endpoint = "/investigate/capacity"

    def capacity(query=""):
        return check(w.call(endpoint + query, token=token), 200)

    assert w.call(endpoint).status_code == 403
    empty = capacity()
    assert empty["available_slots"] == empty["pending"] == 0
    w.sql(f"""insert into role_grants(tenant_id,id,user_id,role,scope,granted_at)
        values('{T}',gen_random_uuid(),'{reviewer}','REVIEWER','CASE_QUEUE',now())""")
    staffed = capacity()
    assert staffed["available_slots"] == 1
    w.sql(
        f"update role_grants set revoked_at=now() where user_id='{reviewer}' and role='REVIEWER'"
    )
    assert capacity()["available_slots"] == 0
    assert capacity("?as_of=" + staffed["as_of"]) == staffed
    w.sql(f"""insert into role_grants(tenant_id,id,user_id,role,scope,granted_at)
        values('{T}',gen_random_uuid(),'{reviewer}','REVIEWER','CASE_QUEUE',now())""")
    assert capacity()["available_slots"] == 1
    for _ in range(2):
        assert create(w, 4).json()["state"] == "HELD"
    assert capacity()["pending"] == 2
    assert capacity("?as_of=" + staffed["as_of"])["pending"] == 0
    cases = check(w.call("/cases", token=token), 200)["items"]
    for case in cases:
        base = "/cases/" + case["id"]
        check(
            w.call(
                base + "/assign",
                {"assignee_id": author},
                key=uid(),
                tag='"1"',
                token=token,
            ),
            200,
        )
        item = check(w.call(base + "/review-requests", token=token), 200)["items"][0]
        data = dict(
            review_request_id=item["id"],
            reason_code="EVIDENCE_CHECK",
            disposition="RELEASE",
        )
        check(
            w.call(
                base + "/dispositions",
                data,
                key=uid(),
                tag=f'"{item["version"]}"',
                token=token,
            ),
            200,
        )
    busy = capacity()
    assert busy["pending"] == 2 and busy["available_slots"] == 0
    assert capacity("?status=PROPOSED")["pending"] == 2
    assert capacity("?status=OPEN")["pending"] == 0
    assert len(check(w.call("/review-requests", token=peer), 200)["items"]) == 2
    assert w.sql("select count(*) from review_grants") == "0"
    for invalid in (
        "bad",
        "2020-01-01T24:00:00Z",
        "2999-01-01T00:00:00Z",
        "2021-02-29T00:00:00Z",
    ):
        assert w.call(endpoint + "?as_of=" + invalid, token=token).status_code == 400
    precise = capacity("?as_of=2020-01-01T00:00:00.123456789Z")
    assert precise["as_of"] == "2020-01-01T00:00:00.123456Z"
    other = "00000000-0000-4000-8000-000000000002"
    w.sql(f"""insert into users(tenant_id,id,external_subject,status) values('{other}','{author}','peer','ACTIVE');
        insert into wallet_sessions values('{other}','{author}','{author}',now()+interval '1 hour',NULL);
        insert into role_grants(tenant_id,id,user_id,role,scope,granted_at)
        values('{other}',gen_random_uuid(),'{author}','ANALYST','CASE_QUEUE',now())""")
    isolated = check(w.call(endpoint, token=w.token(tenant=other, user=author)), 200)
    assert isolated["pending"] == isolated["available_slots"] == 0
    w.sql(
        f"update role_grants set revoked_at=now() where user_id='{reviewer}' and role='REVIEWER'"
    )
    assert capacity("?as_of=" + staffed["as_of"]) == staffed
    assert capacity()["available_slots"] == 0
    assert w.call(endpoint + "?status=OPEN&status=OPEN", token=token).status_code == 400
    w.sql(f"update role_grants set revoked_at=now() where user_id='{author}'")
    assert w.call(endpoint, token=token).status_code == 403
    print(
        "PASS scoped capacity, historical cutoff, overload visibility and no auto-release"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    with sandbox() as wallet:
        run(wallet)
