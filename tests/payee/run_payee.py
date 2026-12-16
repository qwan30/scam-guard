import sys
from pathlib import Path

sys.path.insert(0, str(Path("tests/wallet").resolve()))
from run import T, U, check, create, path, sandbox, uid


def run(w):
    consent = uid()
    w.sql(f"""
      INSERT INTO consents(tenant_id,id,principal_id,purpose,policy_version,granted_at,version)
        VALUES('{T}','{consent}','{U}','PAYEE_CHECK','1',now(),1);
    """)
    intent = create(w)
    route = path(intent) + "/recipient-verifications"
    body = {"consent_id": consent, "method": "MOCK_DIRECTORY"}

    def post(key=None, tag=None, payload=None):
        return w.call(
            route, payload or body, key=key or uid(), tag=tag or intent.headers["ETag"]
        )

    assert post(payload=body | {"status": "MATCH"}).status_code == 400
    assert post(tag='"999"').status_code in (409, 412)
    for index, (name, result) in enumerate(
        [
            ("Nguyễn   Thu", "MATCH"),
            ("Nguyen Thu", "CLOSE_MATCH"),
            ("Nguyễn An", "NO_MATCH"),
            ("Nguyễn Thu", "UNAVAILABLE"),
        ]
    ):
        canonical = uid()
        w.sql(f"""
        INSERT INTO canonical_entities(tenant_id,id,canonical_type,institution,account_key,owner_epoch,source_authority,valid_from,status,revision)
        VALUES('{T}','{canonical}','ACCOUNT','BANK01',repeat('1',64),{index + 1},'MOCK_DIRECTORY',now(),'ACTIVE',1);
        INSERT INTO payee_directory VALUES('{T}','40000000-0000-4000-8000-000000000001','30000000-0000-4000-8000-000000000001','{canonical}',{index + 1},'{name}','Nguyễn Thu',now()+interval '5 minutes',{index == 3})
        ON CONFLICT(tenant_id,recipient_id) DO UPDATE SET canonical_id=excluded.canonical_id,owner_epoch=excluded.owner_epoch,expected_name=excluded.expected_name,unavailable=excluded.unavailable;
        """)
        key = uid()
        response = check(post(key), 201)
        assert response["status"] == result, response
        assert check(post(key), 201) == response
        url = route + "/" + response["id"]
        assert w.call(url).json() == response
        assert w.call(url, token=w.token(tenant=T[:-1] + "2")).status_code == 404
        if index == 0:
            original = url
        else:
            assert w.call(original).status_code == 410
    w.sql(
        f"UPDATE payee_directory SET valid_until=now()-interval '1 second', unavailable=false WHERE tenant_id='{T}' AND recipient_id='40000000-0000-4000-8000-000000000001'"
    )
    stale = check(post(uid()), 201)
    assert stale["status"] == "UNAVAILABLE", stale
    w.sql(f"UPDATE consents SET withdrawn_at=now() WHERE id='{consent}'")
    assert w.call(url).status_code in (404, 410)
    assert post(key).status_code in (404, 410)
    assert w.sql("SELECT count(*) FROM recipient_verifications") == "5"
    print(
        "PASS payee HTTP and Unicode, no implicit match, timeout, epoch fencing, replay and withdrawal"
    )


if __name__ == "__main__":
    with sandbox() as wallet:
        run(wallet)
