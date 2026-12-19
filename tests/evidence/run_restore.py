"""Offline restore drill with disposable synthetic images."""

from pathlib import Path
import secrets
import shutil
import sys
from tempfile import TemporaryDirectory
import psycopg

sys.path.insert(0, str(Path.cwd()))
from pipeline.evidence.restore import export, replay
from pipeline.evidence.purge import Purger
from run_purge import login, ready, receipt
from run_upload import PNG, T, grant, uid, expect, rejected, sandbox
from run_worker import submit


def command(w, *args):
    result = w.pg.exec_run(list(args))
    assert result.exit_code == 0, result.output[-400:]


def drill(w, temp):
    db = "sg_restore_drill"
    root = Path(w.env["WALLET_OBJECT_ROOT"])
    store = root / T
    store.mkdir()
    (store / ".store-id").write_text(T, encoding="ascii")
    clone = temp / "clone"
    journal = temp / "journal"
    journal.mkdir()
    checkpoint = temp / "privacy.enc"
    secret, key = secrets.token_bytes(32), secrets.token_bytes(32)
    consent = grant(w)
    source = submit(w, consent, PNG)
    ready(w, root, source)
    ledger = "SELECT id,amount_minor,direction FROM ledger_entries ORDER BY id"
    opening = w.sql(ledger)
    assert opening
    with login(w, "restore") as source_conn, login(w, "purge") as source_purge:
        purger = Purger(source_purge, T, root, journal, secret)
        purger.archive.provision()
        command(w, "pg_dump", "-U", "postgres", "-Fc", "-f", "/tmp/before", "postgres")
        shutil.copytree(root, clone)
        expect(w.call(f"/consents/{consent}/withdraw", key=uid(), tag='"1"'), 200)
        rid = w.sql(f"SELECT id FROM deletion_requests WHERE source_ref='{source}'")
        assert purger.drain() == ["COMPLETED_ONLINE"]
        receipt(w, rid, "COMPLETED_ONLINE", "BACKUP_PENDING")
        w.stop()
        pin = export(source_conn, purger.archive, key, checkpoint, root)
        assert source.encode() not in checkpoint.read_bytes()
        command(w, "createdb", "-U", "postgres", db)
        command(w, "pg_restore", "-U", "postgres", "-e", "-d", db, "/tmp/before")

        def restored(sql):
            result = w.pg.exec_run(
                [
                    "psql",
                    "-XAtq",
                    "-U",
                    "postgres",
                    "-d",
                    db,
                    "-v",
                    "ON_ERROR_STOP=1",
                    "-c",
                    sql,
                ]
            )
            assert not result.exit_code, result.output
            return result.output.decode().strip()

        def reconnect(conn):
            return psycopg.connect(
                w.env["WALLET_DATABASE_URL"][5:],
                user=conn.info.user,
                password=conn.info.password,
                dbname=db,
                autocommit=True,
            )

        result_count = (
            f"SELECT count(*) FROM evidence_results WHERE evidence_id='{source}'"
        )
        assert restored(result_count) == "1"
        (raw,) = (clone / T / "EVIDENCE_CHECK" / source / "1").iterdir()
        assert raw.read_bytes() == PNG
        with reconnect(source_conn) as target, reconnect(source_purge) as target_purge:
            recovery = Purger(target_purge, T, clone, journal, secret)
            record = journal / T / (rid + ".json")
            record.rename(temp / "missing")
            try:
                replay(target, recovery, key, checkpoint, pin)
            except ValueError as exc:
                assert "inventory mismatch" in str(exc)
            else:
                raise AssertionError("missing tombstone accepted")
            (temp / "missing").rename(record)
            assert replay(target, recovery, key, checkpoint, pin) == (1, 1)
            (clone / T).rename(temp / "offline")
            try:
                replay(target, recovery, key, checkpoint, pin)
            except FileNotFoundError:
                pass
            else:
                raise AssertionError("offline object store accepted")
            (temp / "offline").rename(clone / T)
            assert replay(target, recovery, key, checkpoint, pin) == (1, 1)
            assert restored(result_count) == "0"
            assert not raw.exists()
            assert restored(ledger) == opening
            assert (
                restored(
                    "SELECT count(*) FROM (SELECT posting_id FROM ledger_entries GROUP BY tenant_id,posting_id,currency HAVING sum(CASE WHEN direction='DEBIT' THEN amount_minor ELSE -amount_minor END)<>0) x"
                )
                == "0"
            )
        w.env["WALLET_DATABASE_URL"] = (
            w.env["WALLET_DATABASE_URL"].rsplit("/", 1)[0] + "/" + db
        )
        w.env["WALLET_OBJECT_ROOT"] = str(clone)
        w.start()
        rejected(w.call("/evidence/" + source))
        assert expect(w.call("/consents/" + consent), 200)["status"] == "WITHDRAWN"
        receipt(w, rid, "COMPLETED_ONLINE", "BACKUP_PENDING")
        print(
            "PASS pre-withdrawal pg_dump and object restore, missing journal denial, double replay, original receipt, balanced history"
        )


if __name__ == "__main__":
    with TemporaryDirectory() as tmp, sandbox(tls=True) as wallet:
        drill(wallet, Path(tmp).resolve())
