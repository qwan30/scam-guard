"""Check physical evidence deletion against the TLS wallet and PostgreSQL."""

from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID

import psycopg

sys.path.insert(0, str(Path.cwd()))
from pipeline.evidence.purge import Purger
from pipeline.evidence.worker import Worker
from run_delete import delete
from run_upload import DIGEST, PNG, T, expect, grant, rejected, sandbox, uid
from run_worker import submit


def login(w, role):
    name = f"sg_{role}_{T}"
    password = secrets.token_hex(32)
    w.sql(
        f"""CREATE ROLE "{name}" LOGIN PASSWORD '{password}' IN ROLE sentinel_{role}"""
    )
    return psycopg.connect(
        w.env["WALLET_DATABASE_URL"][5:], user=name, password=password, autocommit=True
    )


def ready(w, root, eid):
    with login(w, "evidence") as conn:
        worker = Worker(conn, T, root, secrets.token_bytes(32), None)
        token = worker.job(eid, "claim")["token"]
        assert worker.job(eid, "scan_clean", token)["status"] == "PROCESSING"
        detail = dict(
            classifier_version="ocr-rules-v1",
            confidence=0,
            uncertain=True,
            spans=[],
            entities=[],
        )
        assert worker.job(eid, "ready", token, detail)["status"] == "READY"
    result = expect(w.call("/evidence/" + eid), 200)
    assert result["status"] == "READY"
    assert (
        w.sql(f"SELECT count(*) FROM evidence_results WHERE evidence_id='{eid}'") == "1"
    )
    return result["version"]


def receipt(w, rid, state, reason):
    data = expect(w.call("/deletion-requests/" + rid), 200)
    assert set(data) == {
        "id",
        "version",
        "status",
        "updated_at",
        "eligible_completion_at",
        "exception_code",
    }
    assert (data["id"], data["status"], data["exception_code"]) == (rid, state, reason)
    assert bool(data["eligible_completion_at"]) == (state == "COMPLETED_ONLINE")


def verify(w, root, journal, eid, rid):
    receipt(w, rid, "COMPLETED_ONLINE", "BACKUP_PENDING")
    rejected(w.call("/evidence/" + eid))
    assert not any(p.is_file() for p in (root / T / "EVIDENCE_CHECK" / eid).rglob("*"))
    assert (
        w.sql(f"SELECT count(*) FROM evidence_results WHERE evidence_id='{eid}'") == "0"
    )
    assert (
        w.sql(
            f"SELECT object_key IS NULL AND sha256=repeat('0',64) FROM evidence_items WHERE id='{eid}'"
        )
        == "t"
    )
    impacts = w.sql(
        f"SELECT artifact_type,status FROM deletion_impacts WHERE request_id='{rid}' ORDER BY artifact_type"
    )
    assert impacts.splitlines() == [
        "BACKUP|PENDING",
        "EVIDENCE_RESULTS|VERIFIED",
        "EXTERNAL_JOURNAL|VERIFIED",
        "RAW_OBJECT|VERIFIED",
    ]
    record = (journal / T / (rid + ".json")).read_bytes()
    assert record and PNG not in record and DIGEST.encode() not in record


def run(w, root, journal, purger):
    purger.archive.provision()
    store = root / T
    store.mkdir(exist_ok=True)
    (store / ".store-id").write_text(T, encoding="ascii")
    consent = grant(w)
    other = T[:-1] + "2"
    token = w.token(tenant=other)
    grant_body = dict(purpose="EVIDENCE_CHECK", policy_version="1")
    foreign = expect(w.call("/consents", grant_body, key=uid(), token=token), 201)
    untouched = submit(w, foreign["id"], PNG, token)
    foreign_path = "/evidence/" + untouched
    foreign_receipt = expect(delete(w, foreign_path, uid(), 2, token), 202)
    (foreign_file,) = (root / other / "EVIDENCE_CHECK" / untouched / "1").iterdir()

    eid = submit(w, consent, PNG)
    version = ready(w, root, eid)
    rid = str(UUID(expect(delete(w, "/evidence/" + eid, uid(), version), 202)["id"]))
    w.sql(f"""DO $$ BEGIN
        INSERT INTO evidence_results(tenant_id,id,evidence_id,revision,classifier_version,confidence,availability_at)
        VALUES ('{T}',gen_random_uuid(),'{eid}',2,'ocr-rules-v1',0,now());
        RAISE EXCEPTION 'late evidence accepted';
    EXCEPTION WHEN check_violation THEN
        IF SQLERRM<>'SOURCE_REVOKED' THEN RAISE; END IF;
    END $$""")
    (journal / T).rename(journal / "offline")
    (journal / T).mkdir()
    try:
        assert purger.drain() == ["PARTIAL"]
        receipt(w, rid, "PARTIAL", "PURGE_PENDING")
        assert not list((journal / T).iterdir())
        assert any((store / "EVIDENCE_CHECK" / eid / "1").iterdir())
    finally:
        (journal / T).rmdir()
        (journal / "offline").rename(journal / T)
    with purger.conn.transaction():
        purger.scope()
        assert purger.step(rid, "verified") == {"status": "STALE"}
    offline = root / "offline"
    store.rename(offline)
    try:
        assert purger.drain() == ["PARTIAL"]
        receipt(w, rid, "PARTIAL", "PURGE_PENDING")
        (raw,) = (offline / "EVIDENCE_CHECK" / eid / "1").iterdir()
        assert raw.read_bytes() == PNG
    finally:
        offline.rename(store)
    execute = psycopg.Connection.execute

    def contend(conn, query, *args, **kwargs):
        if query == "SELECT expire_bindings()":
            return execute(conn, "DO $$ BEGIN RAISE serialization_failure; END $$")
        return execute(conn, query, *args, **kwargs)

    with patch.object(psycopg.Connection, "execute", contend):
        assert purger.drain() == ["RETRY", "COMPLETED_ONLINE"]
    verify(w, root, journal, eid, rid)
    assert purger.drain() == []

    result_id = str(
        UUID(w.sql(f"SELECT purged_result_id FROM evidence_items WHERE id='{eid}'"))
    )
    w.sql(f"""SET ROLE sentinel_core;
    SELECT set_config('app.tenant_id','{T}',true);
    DO $$ BEGIN
        UPDATE evidence_items SET state='READY',object_key='old' WHERE id='{eid}';
        RAISE EXCEPTION 'resurrection accepted';
    EXCEPTION WHEN check_violation THEN
        IF SQLERRM<>'SOURCE_REVOKED' THEN RAISE; END IF;
    END $$""")
    for ref in (eid, result_id):
        w.sql(f"""DO $$ BEGIN
            INSERT INTO artifact_lineage(tenant_id,id,source_type,source_ref,source_revision,artifact_type,artifact_ref,artifact_revision)
            VALUES ('{T}',gen_random_uuid(),'EVIDENCE','{ref}',1,'REPORT',gen_random_uuid(),1);
            RAISE EXCEPTION 'late lineage accepted';
        EXCEPTION WHEN check_violation THEN
            IF SQLERRM<>'SOURCE_REVOKED' THEN RAISE; END IF;
        END $$""")
    expired = submit(w, consent, PNG)
    w.sql(
        f"UPDATE evidence_items SET retention_until=now()-interval '1 second' WHERE id='{expired}'"
    )
    assert purger.drain() == ["COMPLETED_ONLINE"]
    scheduled = str(
        UUID(w.sql(f"SELECT id FROM deletion_requests WHERE source_ref='{expired}'"))
    )
    verify(w, root, journal, expired, scheduled)

    blocked = submit(w, consent, PNG)
    pending = expect(delete(w, "/evidence/" + blocked, uid(), 2), 202)
    w.sql(f"""INSERT INTO artifact_lineage(tenant_id,id,source_type,source_ref,source_revision,artifact_type,artifact_ref,artifact_revision)
        VALUES ('{T}',gen_random_uuid(),'EVIDENCE','{blocked}',2,'REPORT',gen_random_uuid(),1)""")
    assert purger.drain() == ["BLOCKED"]
    receipt(w, pending["id"], "BLOCKED", "REVIEW_REQUIRED")
    (retained,) = (store / "EVIDENCE_CHECK" / blocked / "1").iterdir()
    assert retained.read_bytes() == PNG
    assert foreign_file.read_bytes() == PNG
    assert (
        expect(w.call("/deletion-requests/" + foreign_receipt["id"], token=token), 200)
        == foreign_receipt
    )
    assert not (journal / other).exists()
    print(
        "PASS purge recovery, online verification, tenant isolation, retention and lineage hold"
    )


if __name__ == "__main__":
    with (
        sandbox(tls=True) as wallet,
        TemporaryDirectory() as temp,
        login(wallet, "purge") as conn,
    ):
        objects = Path(wallet.env["WALLET_OBJECT_ROOT"])
        archive = Path(temp).resolve()
        run(
            wallet,
            objects,
            archive,
            Purger(conn, T, objects, archive, secrets.token_bytes(32)),
        )
