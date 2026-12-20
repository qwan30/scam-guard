"""Exercise payment-field custody, matching and conflicting observations over TLS."""

from pathlib import Path
import secrets
from uuid import UUID

from run_binding import BIND, bind, read
from run_purge import login
from run_worker import Worker, derive, submit
from run_upload import PNG, T, U, grant, sandbox, uid
from run import check, check_journal, create, path, send
from pipeline.evidence.context import account_key
from pipeline.evidence.test_context import payload, word


def run(w, worker):
    consent = grant(w)
    payee = grant(w, "PAYEE_CHECK")
    canonical = uid()
    digest = account_key(worker.secret, T, "970436", "00123456")
    w.sql(f"""
        INSERT INTO canonical_entities(tenant_id,id,canonical_type,institution,account_key,owner_epoch,source_authority,valid_from,status,revision)
        VALUES('{T}','{canonical}','ACCOUNT','970436','{digest}',1,'MOCK_DIRECTORY',now(),'ACTIVE',1);
        INSERT INTO payee_directory VALUES('{T}','40000000-0000-4000-8000-000000000001','30000000-0000-4000-8000-000000000001','{canonical}',1,'Thu','Thu',now()+interval '5 minutes',false);
    """)
    good = "SG:970436:00123456:5000:VND"
    original = None
    for words, qr, expected in [
        ([word(good)], [payload()], "VERIFIED_BINDING"),
        ([word()], [], "MISMATCH"),
        ([], [payload(account="123456")], "MISMATCH"),
        ([word(good)], [payload("540550000")], "CONFLICTING"),
        ([word(good), word(good)], [payload(account="123456")], "CONFLICTING"),
        ([word(good, 0.45)], [], "UNAVAILABLE"),
        ([], [payload()[:-1]], "UNAVAILABLE"),
        ([word("SG:00123456:00123456:5000:VND")], [payload()], "UNAVAILABLE"),
        ([], [], "CANDIDATE"),
    ]:
        eid = submit(w, consent, PNG)
        token = worker.job(eid, "claim")["token"]
        assert worker.job(eid, "scan_clean", token)["status"] == "PROCESSING"
        detail = derive(dict(words=words, qr=qr), worker.secret, T)
        if expected == "VERIFIED_BINDING":
            forged = dict(
                detail,
                payment_fields=[
                    dict(detail["payment_fields"][0], institution="00123456")
                ],
            )
            assert worker.job(eid, "ready", token, forged)["status"] == "STALE"
        malformed = dict(detail, payment_fields=[dict(raw="CANARY")])
        assert worker.job(eid, "ready", token, malformed)["status"] == "STALE"
        assert worker.job(eid, "ready", token, detail)["status"] == "READY"
        before = w.sql(
            f"SELECT payment_fields::text FROM evidence_results WHERE evidence_id='{eid}'"
        )
        assert "00123456" not in before
        worker.job(eid, "ready", uid(), dict(detail, payment_fields=[]))
        assert (
            w.sql(
                f"SELECT payment_fields::text FROM evidence_results WHERE evidence_id='{eid}'"
            )
            == before
        )
        initial = create(w)
        linked = bind(
            w,
            initial,
            dict(
                consent_id=consent,
                evidence_id=eid,
                evidence_revision=1,
                intent_version=1,
            ),
        )
        bid = UUID(linked.json()["binding_id"])
        body = dict(consent_id=payee, method="MOCK_DIRECTORY")
        route = path(initial) + "/recipient-verifications"

        def verify():
            return check(
                w.call(route, body, key=uid(), tag=linked.headers["ETag"]), 201
            )["status"]

        def effective():
            tid = UUID(initial.json()["transfer_id"])
            return w.sql(f"""BEGIN;
                SET LOCAL app.tenant_id='{T}';
                SET LOCAL app.user_id='{U}';
                SET LOCAL ROLE sentinel_wallet;
                SELECT relationship FROM current_binding_context('{tid}') WHERE binding_id='{bid}';
                COMMIT;""")

        if expected == "VERIFIED_BINDING":
            w.sql(f"UPDATE payee_directory SET unavailable=true WHERE tenant_id='{T}'")
            assert verify() == "UNAVAILABLE"
            assert effective() == "UNAVAILABLE"
            w.sql(f"UPDATE payee_directory SET unavailable=false WHERE tenant_id='{T}'")
        verified = check(
            w.call(route, body, key=uid(), tag=linked.headers["ETag"]), 201
        )
        assert verified["status"] == "MATCH"
        actual = w.sql(f"SELECT relationship FROM evidence_bindings WHERE id='{bid}'")
        assert actual == expected, (actual, expected)
        if expected == "VERIFIED_BINDING":
            assert effective() == expected
            w.sql(
                f"UPDATE payee_directory SET registered_name='An' WHERE tenant_id='{T}'"
            )
            assert effective() == "UNAVAILABLE"
            assert verify() == "NO_MATCH"
            w.sql(
                f"UPDATE payee_directory SET registered_name='Thu' WHERE tenant_id='{T}'"
            )
            assert effective() == "UNAVAILABLE"
            assert verify() == "MATCH"
            assert effective() == expected
            w.sql(
                f"UPDATE recipient_verifications SET verified_at=now()-interval '2 minutes',expires_at=now()-interval '1 minute' WHERE tenant_id='{T}'"
            )
            assert effective() == "UNAVAILABLE"
            assert verify() == "MATCH"
            assert effective() == expected
        current = read(w, initial)
        assert current.json()["action"] == "ALLOW"
        if expected == "VERIFIED_BINDING":
            original = (current, bid)
        elif expected == "MISMATCH" and original:
            old, old_bid = original
            changed = send(
                w,
                old,
                BIND,
                dict(
                    consent_id=consent,
                    evidence_id=eid,
                    evidence_revision=1,
                    intent_version=2,
                ),
            )
            check(changed, 200)
            initial = old
            bid = old_bid
            linked = changed
            route = path(old) + "/recipient-verifications"
            assert effective() == "UNAVAILABLE"
            assert verify() == "MATCH"
            assert effective() == "CONFLICTING"
            assert verify() == "MATCH"
            assert effective() == "UNAVAILABLE"
            assert (
                w.sql(
                    f"SELECT verification_id IS NOT NULL AND intent_version=3 FROM evidence_bindings WHERE id='{old_bid}'"
                )
                == "t"
            )
            original = None
    check(w.call(f"/consents/{payee}/withdraw", key=uid(), tag='"1"'), 200)
    assert (
        w.sql(f"""BEGIN;
        SET LOCAL app.tenant_id='{T}'; SET LOCAL app.user_id='{U}'; SET LOCAL ROLE sentinel_wallet;
        SELECT count(*) FROM current_binding_context('{UUID(old.json()["transfer_id"])}') WHERE relationship<>'UNAVAILABLE'; COMMIT;""")
        == "0"
    )
    check_journal(w)
    print(
        "PASS revision immutability, verified context, amount and destination mismatch, conflicting sources, uncertain OCR, damaged QR, absent evidence fields"
    )


if __name__ == "__main__":
    with sandbox(tls=True) as wallet, login(wallet, "evidence") as conn:
        run(
            wallet,
            Worker(
                conn,
                T,
                Path(wallet.env["WALLET_OBJECT_ROOT"]),
                secrets.token_bytes(32),
                None,
            ),
        )
