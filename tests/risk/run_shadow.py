"""Run isolated shadow scoring against live Core. Only synthetic candidates are used."""

import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from unittest.mock import patch
from uuid import UUID

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "wallet"))
from run import T, U, check, check_journal, create, path, sandbox, send, transfer, uid


def run(w, folder, pin):
    raw = (folder / "manifest.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == pin
    manifest = json.loads(raw)
    password = secrets.token_hex(32)
    username = f"sg_shadow_{T}"
    w.sql(
        f"""CREATE ROLE "{username}" LOGIN PASSWORD '{password}' IN ROLE sentinel_shadow"""
    )
    url = w.env["WALLET_DATABASE_URL"]
    with psycopg.connect(
        url[5:], user=username, password=password, autocommit=True
    ) as db:
        for query in [
            "SELECT * FROM shadow_inputs",
            "SELECT * FROM ledger_entries",
            "SELECT * FROM transfer_intents",
            "SELECT wallet_decide('{}','{}')",
        ]:
            try:
                db.execute(query)
            except psycopg.errors.InsufficientPrivilege:
                continue
            raise AssertionError(query)
        try:
            db.execute("SELECT * FROM pending_shadow(%s,%s)", (T[:-1] + "2", "0" * 64))
        except psycopg.errors.RaiseException as err:
            assert "FORBIDDEN" in str(err)
        else:
            raise AssertionError("tenant escape")

    def score(name, expected):
        env = os.environ | dict(
            SHADOW_DATABASE_URL=url,
            SHADOW_PASSWORD=password,
            SHADOW_TENANT=T,
            SHADOW_MODEL=str(folder / (name + ".json")),
            SHADOW_DIGEST=manifest["sha256"][name],
        )
        result = subprocess.run(
            ["java", "-jar", "services/core/target/wallet-1.0.0.jar", "shadow-once"],
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            check=True,
            timeout=60,
        )
        assert f"Shadow {name} stored {expected}" in result.stdout, result.stdout

    def vector(r):
        decision = UUID(r.json()["decision_id"])
        data = w.sql(f"""SELECT input FROM shadow_inputs s JOIN risk_decisions d
            ON (s.tenant_id,s.snapshot_id)=(d.tenant_id,d.feature_snapshot_id)
            JOIN feature_snapshots f ON (f.tenant_id,f.id)=(s.tenant_id,s.snapshot_id)
            WHERE (s.input->>'as_of')::timestamptz=f.as_of AND d.id='{decision}' AND s.input_hash=contract_digest(s.input)""")
        assert data, "Missing, mistimed or invalid shadow capture"
        return json.loads(data)

    initial = create(w)
    assert vector(initial)["device_missing"]
    w.sql(
        f"UPDATE wallet_sessions SET device_ref=gen_random_uuid() WHERE tenant_id='{T}' AND user_id='{U}'"
    )
    other = w.token(tenant=T[:-1] + "2")
    check(w.call("/transfers", transfer(), key=uid(), token=other), 201)
    known = create(w)
    assert vector(known)["features"] == [5000, 1, 5000, 1, 1, 0, 0, 0, 0, 1, 0]
    second = create(w)
    assert vector(second)["features"] == [5000, 2, 10000, 2, 2, 1, 0, 0, 0, 1, 0]
    assert create(w, 5).json()["action"] == "DENY"
    canonical = uid()
    w.sql(f"""
        INSERT INTO canonical_entities(tenant_id,id,canonical_type,institution,account_key,owner_epoch,source_authority,valid_from,status,revision)
        VALUES('{T}','{canonical}','ACCOUNT','BANK01',repeat('1',64),1,'MOCK_DIRECTORY',now(),'ACTIVE',1);
        INSERT INTO payee_directory VALUES('{T}','40000000-0000-4000-8000-000000000001','30000000-0000-4000-8000-000000000001','{canonical}',1,'Thu','Thu',now()+interval '5 minutes',false)
    """)
    consent = check(
        w.call("/consents", dict(purpose="PAYEE_CHECK", policy_version="1"), key=uid()),
        201,
    )["id"]
    check(
        w.call(
            path(second) + "/recipient-verifications",
            dict(consent_id=consent, method="MOCK_DIRECTORY"),
            key=uid(),
            tag=second.headers["ETag"],
        ),
        201,
    )
    check(send(w, second, "reevaluate"), 202)
    fresh = w.call(path(second))
    assert check(fresh, 200)["action"] == "ALLOW"
    assert vector(fresh)["features"][6:10] == [1, 0, 0, 0]
    for name in ("B0", "B1", "B2"):
        score(name, 5)
    score("B1", 0)
    assert w.sql("SELECT count(*) FROM shadow_scores WHERE status='SCORED'") == "12"
    assert (
        w.sql("SELECT count(*) FROM shadow_scores WHERE status='MISSING_DEVICE'") == "3"
    )
    assert (
        w.sql("SELECT count(*) FROM ledger_postings WHERE transfer_id IS NOT NULL")
        == "0"
    )
    check(w.call(f"/consents/{consent}/withdraw", key=uid(), tag='"1"'), 200)
    assert w.sql("SELECT count(*) FROM shadow_scores") == "12"
    assert (
        w.sql("SELECT count(*) FROM shadow_inputs WHERE consent_id IS NOT NULL") == "0"
    )
    with psycopg.connect(url[5:], user=username, password=password) as db:
        snapshot = db.execute(
            "SELECT snapshot_id FROM pending_shadow(%s,%s) WHERE NOT device_missing LIMIT 1",
            (T, "f" * 64),
        ).fetchone()[0]
        w.sql(f"UPDATE tenants SET status='SUSPENDED' WHERE id='{T}'")
        try:
            assert not db.execute(
                "SELECT save_shadow(%s,%s,%s,'B0',0.2,'SCORED')",
                (T, snapshot, "f" * 64),
            ).fetchone()[0]
        finally:
            w.sql(f"UPDATE tenants SET status='ACTIVE' WHERE id='{T}'")
    lock_password = secrets.token_hex(32)
    w.sql(
        f"CREATE ROLE shadow_lock_test LOGIN PASSWORD '{lock_password}'; GRANT ALL ON shadow_inputs TO shadow_lock_test"
    )
    with psycopg.connect(
        url[5:], user="shadow_lock_test", password=lock_password
    ) as db:
        db.execute("LOCK TABLE shadow_inputs IN ACCESS EXCLUSIVE MODE")
        isolated = create(w)
        assert isolated.json()["action"] == "ALLOW"
        assert check(send(w, isolated), 200)["state"] == "POSTED"
    assert (
        w.sql(
            f"SELECT count(*) FROM shadow_inputs s JOIN risk_decisions d ON s.snapshot_id=d.feature_snapshot_id WHERE d.id='{UUID(isolated.json()['decision_id'])}'"
        )
        == "0"
    )
    assert check(send(w, known), 409)["error_code"] == "REEVALUATION_REQUIRED"
    stale = w.call(path(known))
    assert check(stale, 200)["state"] == "RETRY_REQUIRED"
    assert (
        w.sql(
            f"select count(*) from ledger_postings where transfer_id='{UUID(known.json()['transfer_id'])}'"
        )
        == "0"
    )
    check(send(w, stale, "reevaluate"), 202)
    renewed = w.call(path(known))
    assert check(renewed, 200)["decision_id"] != known.json()["decision_id"]
    assert vector(renewed)["features"][6:10] == [0, 0, 0, 1]
    assert check(send(w, renewed), 200)["state"] == "POSTED"
    print(
        "PASS changed directory fences the original confirmation and requires a new decision with withdrawn payee input excluded"
    )
    w.stop()
    w.env["WALLET_SHADOW_CAPTURE"] = "false"
    w.start()
    disabled = create(w)
    assert (
        w.sql(
            f"SELECT device_ref IS NULL FROM transfer_intents WHERE id='{UUID(disabled.json()['transfer_id'])}'"
        )
        == "t"
    )
    check_journal(w)
    print(
        "PASS isolated B0/B1/B2 shadow scoring, exact window inputs, missing device, payee withdrawal, replay, tenant and posting isolation"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with (
        patch.dict(os.environ, {"WALLET_SHADOW_CAPTURE": "true"}),
        sandbox(tls=True) as wallet,
    ):
        run(wallet, Path(sys.argv[1]), sys.argv[2])
