"""Replay an independently pinned privacy checkpoint in an offline restore clone."""

import argparse
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path

import psycopg
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from psycopg.types.json import Jsonb

from pipeline.evidence.purge import (
    Archive,
    Purger,
    canonical,
    check_store,
    checked,
    sync_dir,
)


def seal(data, key, tenant):
    nonce = os.urandom(12)
    payload = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    blob = nonce + AESGCM(key).encrypt(
        nonce, payload, ("restore-v1/" + canonical(tenant)).encode()
    )
    return blob, hashlib.sha256(blob).hexdigest()


def open_manifest(blob, key, tenant, pin):
    from cryptography.exceptions import InvalidTag

    if len(blob) < 28 or not hmac.compare_digest(hashlib.sha256(blob).hexdigest(), pin):
        raise ValueError("checkpoint mismatch")
    try:
        payload = AESGCM(key).decrypt(
            blob[:12], blob[12:], ("restore-v1/" + canonical(tenant)).encode()
        )
    except InvalidTag as error:
        raise ValueError("checkpoint authentication failed") from error
    return json.loads(payload)


def query(conn, tenant, statement, params=()):
    with conn.transaction():
        conn.execute("SET LOCAL lock_timeout='5s'")
        conn.execute("SELECT set_config('app.tenant_id',%s,true)", (canonical(tenant),))
        return conn.execute(statement, params).fetchone()[0]


def check_archive(archive, data):
    expected = {
        item["request_id"]: {
            k: item[k]
            for k in ("request_id", "source_ref", "source_revision", "effective_at")
        }
        for item in data["deletions"]
    }
    actual = {item["request_id"]: item for item in archive.records()}
    if expected != actual or len(expected) != len(data["deletions"]):
        raise ValueError("deletion inventory mismatch")


def separate(path, archive, root):
    if path.resolve().is_relative_to(
        archive.directory.parent
    ) or path.resolve().is_relative_to(Path(root).resolve(strict=True)):
        raise ValueError("checkpoint must be outside journal and object stores")


def export(conn, archive, key, path, root):
    separate(path, archive, root)
    if key == archive.key:
        raise ValueError("use independent keys")
    data = query(conn, archive.tenant, "SELECT restore_manifest()")
    check_archive(archive, data)
    blob, pin = seal(data, key, archive.tenant)
    with path.open("xb") as output:
        output.write(blob)
        output.flush()
        os.fsync(output.fileno())
    sync_dir(path.parent)
    return pin


def replay(conn, purger, key, path, pin):
    if (
        not conn.autocommit
        or not conn.info.dbname.startswith("sg_restore_")
        or key == purger.archive.key
    ):
        raise ValueError("offline restore configuration required")
    identity = "SELECT current_database(),(SELECT oid FROM pg_database WHERE datname=current_database()),inet_server_addr(),inet_server_port()"
    if conn.execute(identity).fetchone() != purger.conn.execute(identity).fetchone():
        raise ValueError("purge and restore targets differ")
    separate(path, purger.archive, purger.root)
    tenant = purger.tenant
    check_store(purger.root, tenant)
    data = open_manifest(path.read_bytes(), key, tenant, pin)
    check_archive(purger.archive, data)
    result = query(conn, tenant, "SELECT restore_apply(%s)", (Jsonb(data),))
    if result != {"status": "FENCED"}:
        raise ValueError("privacy fence incomplete")
    for item in data["deletions"]:
        if purger.process(item["request_id"]) not in ("COMPLETED_ONLINE", "COMPLETED"):
            raise ValueError("restore purge pending")
        directory = purger.root
        for component in (tenant, "EVIDENCE_CHECK", canonical(item["source_ref"])):
            directory = directory / component
            try:
                checked(directory)
            except FileNotFoundError:
                break
        else:
            for child in directory.iterdir():
                checked(child)
                if child.name != "1" or not child.is_dir() or any(child.iterdir()):
                    raise ValueError("restored object still present")
    check_archive(purger.archive, data)
    if query(conn, tenant, "SELECT restore_verify(%s)", (Jsonb(data),)) is not True:
        raise ValueError("restore verification failed")
    check_store(purger.root, tenant)
    return len(data["deletions"]), len(data["withdrawals"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["export", "replay"])
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    tenant = os.environ["EVIDENCE_TENANT"]
    key = base64.b64decode(os.environ["RESTORE_KEY"], validate=True)
    journal = Path(os.environ["PURGE_JOURNAL_ROOT"])
    secret = base64.b64decode(os.environ["PURGE_JOURNAL_KEY"], validate=True)
    with psycopg.connect(os.environ["RESTORE_DSN"], autocommit=True) as conn:
        if args.action == "export":
            print(
                export(
                    conn,
                    Archive(journal, tenant, secret),
                    key,
                    args.path,
                    os.environ["WALLET_OBJECT_ROOT"],
                )
            )
        else:
            with psycopg.connect(
                os.environ["PURGE_DSN"], autocommit=True
            ) as purge_conn:
                purger = Purger(
                    purge_conn,
                    tenant,
                    os.environ["WALLET_OBJECT_ROOT"],
                    journal,
                    secret,
                )
                print(
                    "Reconciled deletions and withdrawals",
                    replay(conn, purger, key, args.path, os.environ["RESTORE_PIN"]),
                )


if __name__ == "__main__":
    main()
