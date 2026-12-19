import sys
from pathlib import Path

sys.path.insert(0, str(Path("tests/cases").resolve()))
from run_cases import analyst, check, create, sandbox, uid
from run import U


def run(w):
    owner, token = analyst(w)
    other, peer = analyst(w)
    held = create(w, 4).json()
    decision = "/risk/decisions/" + held["decision_id"]
    case = check(w.call("/cases", token=token), 200)["items"][0]
    assignment = "/cases/" + case["id"] + "/assign"
    assert w.call(decision).status_code == 403
    assert w.call(decision, token=token).status_code == 404
    check(
        w.call(assignment, {"assignee_id": owner}, key=uid(), tag='"1"', token=token),
        200,
    )
    full = check(w.call(decision, token=token), 200)
    tenant = "00000000-0000-4000-8000-000000000002"
    w.sql(f"""insert into role_grants(tenant_id,id,user_id,role,scope,granted_at)
              values('{tenant}',gen_random_uuid(),'{U}','ANALYST','CASE_QUEUE',now())""")
    assert w.call(decision, token=w.token(tenant=tenant)).status_code == 404
    assert full["intent_id"] == held["transfer_id"]
    assert full["review_scope"]["review_request_id"]
    assert w.call(decision, token=peer).status_code == 404
    check(
        w.call(assignment, {"assignee_id": other}, key=uid(), tag='"2"', token=token),
        200,
    )
    assert w.call(decision, token=token).status_code == 404
    assert check(w.call(decision, token=peer), 200) == full
    w.sql(f"UPDATE case_intents SET active=false WHERE case_id='{case['id']}'")
    assert w.call(decision, token=peer).status_code == 404
    assert (
        w.sql(f"""select count(*) from audit_log where resource_ref='{held["decision_id"]}'
                    and action='DECISION_READ'""")
        == "2"
    )
    w.sql(f"update wallet_sessions set revoked_at=now() where user_id='{other}'")
    assert w.call(decision, token=peer).status_code == 401
    print("PASS assigned decision, handover and inactive membership")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    with sandbox() as wallet:
        run(wallet)
