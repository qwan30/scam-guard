from sandbox import U, T, sandbox, uid


def verify_admin(w):
    path = "/admin/reconciliation"
    listing = path + "/exceptions"
    run = uid()
    detail = path + "/runs/" + run
    other = T[:-1] + "2"
    w.sql(f"""
        INSERT INTO reconciliation_runs(tenant_id,id,cutoff,source_watermarks,totals,scope,state,version)
        VALUES ('{T}','{run}',now(),'{{}}','{{}}','INTEGRATED_OBSERVATION','COMPLETED',2);
        INSERT INTO reconciliation_exceptions(tenant_id,id,run_id,difference_type,state,version)
        SELECT '{T}',gen_random_uuid(),'{run}','UNKNOWN','OPEN',1 FROM generate_series(1,3);
    """)
    assert w.call(detail).status_code == 403
    assert w.call(listing).status_code == 403
    for tenant in (T, other):
        w.sql(f"""INSERT INTO role_grants(tenant_id,id,user_id,role,scope,granted_at)
            VALUES ('{tenant}',gen_random_uuid(),'{U}','ADMIN','RECONCILIATION',now())""")
    response = w.call(detail)
    assert response.status_code == 200, response.text
    assert response.headers["ETag"] == '"2"'
    assert response.json() == dict(
        id=run,
        version=2,
        status="COMPLETED",
        cutoff=response.json()["cutoff"],
        exception_count=3,
    )
    assert response.json()["cutoff"].endswith("Z")
    assert w.call(detail, token=w.token(other)).status_code == 404
    assert w.call(listing, token=w.token(other)).json()["items"] == []
    request = dict(source_ref=uid(), as_of=response.json()["cutoff"])
    route = path + "/runs"
    assert w.call(route, request, key=uid()).status_code == 404
    assert w.call(route, request | {"as_of": "invalid"}, key=uid()).status_code == 400
    assert w.call(route, request, method="POST").status_code == 400
    first_page = w.call(listing + "?limit=2")
    page = first_page.json()
    assert page["has_more"] and len(page["items"]) == 2
    more = listing + "?cursor=" + page["next_cursor"]
    next_page = w.call(more)
    last = next_page.json()
    assert first_page.headers["ETag"] != next_page.headers["ETag"]
    assert not last["has_more"] and last["next_cursor"] is None
    items = page["items"] + last["items"]
    assert len(items) == len({item["id"] for item in items}) == 3
    for item in items:
        assert item == dict(
            id=item["id"], version=1, status="OPEN", difference_type="UNKNOWN"
        )
    proposal = dict(resolution_code="VERIFY_PROVIDER", evidence_refs=[run])
    endpoint = listing + "/" + items[0]["id"] + "/proposals"
    assert w.call(endpoint, proposal, key=uid(), tag='"1"').status_code == 403
    assert w.call(endpoint, proposal, key=uid()).status_code == 428
    assert w.call(more, token=w.token(other)).status_code == 400
    assert w.call(listing + "?limit=101").status_code == 400
    w.sql(
        f"UPDATE role_grants SET revoked_at=now() WHERE tenant_id='{T}' AND role='ADMIN'"
    )
    assert w.call(more).status_code == 403
    print(
        "PASS reconciliation admin detail, pagination, minimal fields, tenant isolation and revoked grant"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with sandbox() as wallet:
        verify_admin(wallet)
