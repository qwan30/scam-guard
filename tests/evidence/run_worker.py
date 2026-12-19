"""Run after building the isolated decoder and its synthetic fixtures target."""

import base64
import os
import time
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
from uuid import UUID

import psycopg

sys.path.insert(0, str(Path.cwd()))
from pipeline.evidence.worker import Worker, derive
from run_upload import T, PNG, sandbox, uid, grant, expect, put


def submit(w, consent, data, token=None):
    digest = hashlib.sha256(data).hexdigest()
    body = dict(
        consent_id=consent, media_type="image/png", size_bytes=len(data), sha256=digest
    )
    cap = expect(w.call("/evidence/uploads", body, key=uid(), token=token), 201)
    assert put(w, cap["upload_url"], data=data, token=token).status_code == 204
    eid = str(UUID(cap["id"]))
    expect(
        w.call(
            f"/evidence/{eid}/complete",
            dict(sha256=digest),
            key=uid(),
            token=token,
            tag='"1"',
        ),
        202,
    )
    return eid


def run(w, worker, password):
    consent = grant(w)
    foreign = T[:-1] + "2"
    token = w.token(tenant=foreign)
    other = expect(
        w.call(
            "/consents",
            dict(purpose="EVIDENCE_CHECK", policy_version="1"),
            key=uid(),
            token=token,
        ),
        201,
    )
    foreign_id = submit(w, other["id"], PNG, token)
    wrong = Worker(worker.conn, foreign, worker.root, worker.secret, worker.image)
    assert wrong.drain() == []
    assert wrong.job(foreign_id, "claim") == {"status": "REVOKED"}
    data = subprocess.check_output(
        ["docker", "run", "--rm", "--network=none", "scamguard-decoder:fixtures", "PNG"]
    )
    eid = submit(w, consent, data)
    submit(w, consent, PNG[:12])
    with psycopg.connect(
        w.env["WALLET_DATABASE_URL"][5:], user=f"sg_evidence_{T}", password=password
    ) as lock:
        lock.execute("SELECT set_config('app.tenant_id',%s,true)", (T,))
        assert (
            lock.execute(
                "SELECT evidence_job(%s,'claim',null,null)", (eid,)
            ).fetchone()[0]["status"]
            == "QUARANTINED"
        )
        assert worker.drain() == ["RETRY", "REJECTED"]
        lock.rollback()
    assert worker.drain() == ["READY"]
    assert worker.process(eid) == "READY"
    assert expect(w.call("/evidence/" + eid), 200)["status"] == "READY"
    result = json.loads(
        w.sql(
            f"SELECT jsonb_build_object('spans',spans,'entities',convert_from(extracted_entities,'UTF8')::jsonb) FROM evidence_results WHERE evidence_id='{eid}'"
        )
    )
    assert result["spans"][0]["code"] == "TRANSFER"
    assert result["entities"][0]["source"] == "QR"
    assert result["entities"][0]["reputation"] == "UNKNOWN"
    assert (
        w.sql(
            f"SELECT count(*) FROM outbox WHERE aggregate_id='{eid}' AND event_type='evidence.ready.v1'"
        )
        == "1"
    )
    for canary in ["synthetic.invalid", "PRIVATE_CANARY", "TEST"]:
        assert canary not in str(result)
    assert worker.process(submit(w, consent, PNG[:12])) == "REJECTED"
    blank = submit(w, consent, PNG)
    assert worker.process(blank) == "READY"
    assert (
        w.sql(f"SELECT uncertain FROM evidence_results WHERE evidence_id='{blank}'")
        == "t"
    )
    lost = submit(w, consent, PNG)
    job = worker.job(lost, "claim")
    assert worker.job(lost, "claim") == {"status": "BUSY"}
    for attempt in range(2, 4):
        w.sql(
            f"UPDATE evidence_items SET lease_until=now()-interval '1 second' WHERE id='{lost}'"
        )
        old = job["token"]
        job = worker.job(lost, "claim")
        assert job["attempts"] == attempt and old != job["token"]
        assert worker.job(lost, "scan_clean", old) == {"status": "STALE"}
    assert worker.job(lost, "fail", job["token"]) == {"status": "FAILED"}
    assert worker.job(lost, "claim") == {"status": "EXHAUSTED"}
    pending = submit(w, consent, PNG)
    token = worker.job(pending, "claim")["token"]
    assert worker.job(pending, "scan_clean", token)["status"] == "PROCESSING"
    detail = derive({"words": [], "qr": []}, worker.secret, T)
    assert (
        worker.job(pending, "ready", token, dict(detail, raw="PRIVATE_CANARY"))[
            "status"
        ]
        == "STALE"
    )
    expect(w.call(f"/consents/{consent}/withdraw", key=uid(), tag='"1"'), 200)
    assert worker.job(pending, "ready", token, detail) == {"status": "REVOKED"}
    assert worker.drain() == []
    assert (
        w.sql(f"SELECT count(*) FROM evidence_results WHERE evidence_id='{pending}'")
        == "0"
    )
    print(
        "PASS live TLS -> PostgreSQL -> isolated OCR/QR, rejection, uncertainty, retry fencing, revocation"
    )


def reconnect(w, password, image):
    consent = grant(w)
    dsn = psycopg.conninfo.make_conninfo(
        w.env["WALLET_DATABASE_URL"][5:],
        user=f"sg_evidence_{T}",
        password=password,
        application_name="sg_recovery",
    )
    env = dict(
        os.environ,
        EVIDENCE_DSN=dsn,
        EVIDENCE_TENANT=T,
        WALLET_OBJECT_ROOT=w.env["WALLET_OBJECT_ROOT"],
        EVIDENCE_DECODER_ID=image,
        EVIDENCE_ENTITY_KEY=base64.b64encode(secrets.token_bytes(32)).decode(),
    )
    process = subprocess.Popen(
        [sys.executable, "-X", "utf8", "-m", "pipeline.evidence.worker"], env=env
    )
    try:
        for _ in range(40):
            assert process.poll() is None
            if (
                w.sql(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE application_name='sg_recovery'"
                )
                == "t"
            ):
                break
            time.sleep(0.25)
        else:
            raise AssertionError("worker never connected")
        eid = submit(w, consent, PNG)
        for _ in range(90):
            assert process.poll() is None
            if expect(w.call("/evidence/" + eid), 200)["status"] == "READY":
                print(
                    "PASS polling worker reconnected after PostgreSQL terminated its session"
                )
                return
            time.sleep(0.5)
        raise AssertionError("worker did not resume")
    finally:
        process.terminate()
        process.wait(timeout=10)


if __name__ == "__main__":
    image = subprocess.check_output(
        ["docker", "image", "inspect", "--format={{.Id}}", "scamguard-decoder:v1"],
        text=True,
    ).strip()
    print("Decoder", image)
    with sandbox(tls=True) as wallet:
        password = secrets.token_hex(32)
        wallet.sql(
            f"CREATE ROLE \"sg_evidence_{T}\" LOGIN PASSWORD '{password}' IN ROLE sentinel_evidence"
        )
        with psycopg.connect(
            wallet.env["WALLET_DATABASE_URL"][5:],
            user=f"sg_evidence_{T}",
            password=password,
            autocommit=True,
        ) as conn:
            run(
                wallet,
                Worker(
                    conn,
                    T,
                    wallet.env["WALLET_OBJECT_ROOT"],
                    secrets.token_bytes(32),
                    image,
                ),
                password,
            )
        reconnect(wallet, password, image)
