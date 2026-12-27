import sys
from pathlib import Path

sys.path.insert(0, str(Path("tests/wallet").resolve()))
from run import T, check, create, path, sandbox, uid, check_journal, simultaneous


def run(w):
    grant = {"purpose": "PAYEE_CHECK", "policy_version": "1"}
    key_grant = uid()
    created = check(w.call("/consents", grant, key=key_grant), 201)
    assert created["status"] == "ACTIVE"
    assert check(w.call("/consents", grant, key=key_grant), 201) == created
    assert (
        check(
            w.call("/consents", dict(grant, purpose="EVIDENCE_CHECK"), key=key_grant),
            409,
        )["error_code"]
        == "IDEMPOTENCY_CONFLICT"
    )
    assert (
        check(w.call("/consents", grant, key=uid()), 409)["error_code"]
        == "STATE_CONFLICT"
    )
    consent = created["id"]
    resource = "/consents/" + consent
    assert check(w.call(resource), 200) == created
    assert w.call(resource, token=w.token(tenant=T[:-1] + "2")).status_code == 404
    assert w.call(resource + "/withdraw", key=uid(), tag='"2"').status_code == 412
    assert (
        w.call(
            resource + "/withdraw",
            key=uid(),
            tag='"1"',
            token=w.token(tenant=T[:-1] + "2"),
        ).status_code
        == 404
    )
    assert (
        w.call("/consents", dict(grant, policy_version="0"), key=uid()).status_code
        == 409
    )
    other = w.token(user="10000000-0000-4000-8000-000000000002")
    assert w.call(resource, token=other).status_code == 404
    assert (
        w.call(resource + "/withdraw", key=uid(), tag='"1"', token=other).status_code
        == 404
    )
    evidence = dict(grant, purpose="EVIDENCE_CHECK")
    grants = simultaneous(3, lambda _: w.call("/consents", evidence, key=uid()))
    assert sorted(x.status_code for x in grants) == [201, 409, 409]
    evidence_id = next(x.json()["id"] for x in grants if x.ok)
    intent = create(w)
    route = path(intent) + "/recipient-verifications"
    body = {"consent_id": consent, "method": "MOCK_DIRECTORY"}

    def post(key=None, tag=None, payload=None):
        return w.call(
            route, payload or body, key=key or uid(), tag=tag or intent.headers["ETag"]
        )

    assert post(payload=body | {"status": "MATCH"}).status_code == 400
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
        if index == 1:
            assert check(post(), 201)["status"] == "UNAVAILABLE"
        w.sql(f"""update authority_epochs set epoch={index + 1},resource_version={index + 1}
            where tenant_id='{T}' and resource_type='RECIPIENT' and resource_id='40000000-0000-4000-8000-000000000001'""")
        if index == 1:
            w.sql(
                f"update payee_directory set expected_name=registered_name where tenant_id='{T}'"
            )
            assert check(post(), 201)["status"] == "UNAVAILABLE"
            w.sql(
                f"update payee_directory set expected_name='Nguyen Thu' where tenant_id='{T}'"
            )
            print(
                "PASS matching directory and new authority owner never validate the previous intent"
            )
        if index:
            intent = create(w)
            route = path(intent) + "/recipient-verifications"
        if index == 0:
            stale_key = uid()
            assert post(stale_key, tag='"999"').status_code == 412
            assert (
                post(stale_key, tag='"999"').headers["Idempotency-Replayed"] == "true"
            )
            assert check(post(stale_key), 409)["error_code"] == "IDEMPOTENCY_CONFLICT"
            assert post(payload=body | {"consent_id": evidence_id}).status_code == 404
        key = uid()
        response = check(post(key), 201)
        assert response["status"] == result, response
        assert check(post(key), 201) == response
        url = route + "/" + response["id"]
        assert w.call(url).json() == response
        assert w.call(url, token=w.token(tenant=T[:-1] + "2")).status_code == 404
        if index == 0:
            original = url
            w.sql(f"update payee_directory set unavailable=true where tenant_id='{T}'")
            assert w.call(original).status_code == 410
            w.sql(f"update payee_directory set unavailable=false where tenant_id='{T}'")
            restored = w.call(original)
            assert restored.status_code == 410, restored.status_code
            assert post(key).status_code == 410
            print(
                "PASS directory change and restoration cannot resurrect old payee results"
            )
        else:
            assert w.call(original).status_code == 410
    w.sql(
        f"UPDATE payee_directory SET valid_until=now()-interval '1 second', unavailable=false WHERE tenant_id='{T}' AND recipient_id='40000000-0000-4000-8000-000000000001'"
    )
    stale = check(post(uid()), 201)
    assert stale["status"] == "UNAVAILABLE", stale
    withdrawal = uid()
    withdrawn = check(w.call(resource + "/withdraw", key=withdrawal, tag='"1"'), 200)
    assert withdrawn["status"] == "WITHDRAWN" and withdrawn["version"] == 2
    assert (
        check(w.call(resource + "/withdraw", key=withdrawal, tag='"1"'), 200)
        == withdrawn
    )
    assert check(w.call(resource), 200) == withdrawn
    assert w.call("/consents", grant, key=key_grant).status_code == 410
    assert (
        w.sql("select count(*) from outbox where event_type='consent.status.v1'") == "3"
    )
    assert (
        w.sql(
            f"select epoch from authority_epochs where resource_type='CONSENT' and resource_id='{consent}'"
        )
        == "2"
    )
    assert (
        w.sql(
            f"select count(*) from audit_log where resource_ref='{consent}' and retention_class='NONFINANCIAL' and purge_after=at+interval '90 days'"
        )
        == "2"
    )
    assert check(w.call("/consents/" + evidence_id), 200)["status"] == "ACTIVE"
    replacement = check(w.call("/consents", grant, key=uid()), 201)
    assert replacement["id"] != consent
    check_journal(w)
    assert w.call(url).status_code in (404, 410)
    assert post(key).status_code in (404, 410)
    assert w.sql("SELECT count(*) FROM recipient_verifications") == "7"
    assert (
        w.sql("""select count(*) from outbox o join recipient_verifications v
        on (o.tenant_id,o.aggregate_id)=(v.tenant_id,v.id)
        where event_type='recipient_verification.status.v1' and aggregate_version=1
        and payload=jsonb_build_object('resource_ref',v.id,'status','RECORDED')""")
        == "7"
    )
    print(
        "PASS stale payment owner abstains, terminal conflict replay and seven redacted recipient verification events"
    )
    print(
        "PASS payee HTTP and Unicode, no implicit match, timeout, epoch fencing, replay and withdrawal"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    with sandbox() as wallet:
        run(wallet)
