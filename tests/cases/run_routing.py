import sys
from pathlib import Path
from threading import Barrier
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(Path("tests/cases").resolve()))
from run_cases import analyst, check, create, sandbox, uid, T


def run(w):
    author, token = analyst(w)
    reviewers = [analyst(w) for _ in range(2)]
    for reviewer, _ in reviewers:
        w.sql(f"""insert into role_grants(tenant_id,id,user_id,role,scope,granted_at)
            values('{T}',gen_random_uuid(),'{reviewer}','REVIEWER','CASE_QUEUE',now())""")
    for _ in range(4):
        assert create(w, 4).json()["state"] == "HELD"
    cases = check(w.call("/cases", token=token), 200)["items"]
    barrier = Barrier(4)

    def propose(case):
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
            reason_code="NEEDS_REVIEW",
            disposition="RELEASE",
        )
        barrier.wait(timeout=15)
        return check(
            w.call(
                base + "/dispositions",
                data,
                key=uid(),
                tag=f'"{item["version"]}"',
                token=token,
            ),
            200,
        )["id"]

    with ThreadPoolExecutor(4) as pool:
        requests = set(pool.map(propose, cases))
    inboxes = [
        check(w.call("/review-requests", token=peer), 200)["items"]
        for _, peer in reviewers
    ]
    sizes = [len(rows) for rows in inboxes]
    assert sizes == [2, 2], sizes
    assert len(requests) == 4 and requests == {
        item["id"] for rows in inboxes for item in rows
    }
    assert (
        check(w.call("/investigate/capacity", token=token), 200)["available_slots"] == 0
    )
    assert w.sql("select count(*) from review_grants") == "0"
    print(
        "PASS four concurrent proposals distributed across two reviewers, all requests visible once"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    with sandbox() as wallet:
        run(wallet)
