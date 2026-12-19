"""Purge the sandbox image stores, retaining minimal authenticated tombstones."""

import base64
from datetime import datetime
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import time
from uuid import UUID

import psycopg


def canonical(value):
    result = str(UUID(str(value)))
    if str(value) != result:
        raise ValueError("noncanonical identifier")
    return result


def checked(path):
    info = path.lstat()
    if (
        stat.S_ISLNK(info.st_mode)
        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError("unexpected link")
    return info


def sync_dir(directory):
    if os.name != "nt":
        fd = os.open(directory, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


class Archive:
    def __init__(self, root, tenant, key):
        if len(key) < 32:
            raise ValueError("independent journal key required")
        self.tenant = canonical(tenant)
        self.directory = Path(root).resolve(strict=True) / self.tenant
        self.key = key

    def identity(self):
        return (
            hmac.digest(self.key, ("purge-mount/" + self.tenant).encode(), "sha256")
            .hex()
            .encode()
        )

    def provision(self):
        self.directory.mkdir(mode=0o700)
        with (self.directory / ".journal-id").open("xb") as stream:
            stream.write(self.identity())
            stream.flush()
            os.fsync(stream.fileno())
        sync_dir(self.directory)
        sync_dir(self.directory.parent)

    def mounted(self):
        checked(self.directory)
        marker = self.directory / ".journal-id"
        info = checked(marker)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_size != 64
            or not hmac.compare_digest(marker.read_bytes(), self.identity())
        ):
            raise ValueError("journal unavailable")

    def encode(self, entry):
        payload = json.dumps(
            {"tenant": self.tenant, "entry": entry},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        tag = hmac.new(
            self.key, b"deletion-journal-v1/" + payload, hashlib.sha256
        ).hexdigest()
        return json.dumps(
            {"tag": tag, "entry": entry}, sort_keys=True, separators=(",", ":")
        ).encode()

    def read(self, path):
        self.mounted()
        info = checked(path)
        if not stat.S_ISREG(info.st_mode) or info.st_size > 2048:
            raise ValueError("invalid journal entry")
        raw = path.read_bytes()
        parsed = json.loads(raw)
        if not isinstance(parsed, dict) or not isinstance(parsed.get("entry"), dict):
            raise ValueError("invalid journal")
        entry = parsed["entry"]
        if (
            set(entry)
            != {"source_ref", "source_revision", "request_id", "effective_at"}
            or type(entry["source_revision"]) is not int
            or entry["source_revision"] < 1
        ):
            raise ValueError("invalid tombstone")
        canonical(entry["source_ref"])
        stamp = entry["effective_at"]
        if not isinstance(stamp, str) or not stamp.endswith("Z"):
            raise ValueError("invalid timestamp")
        datetime.fromisoformat(stamp)
        if not hmac.compare_digest(raw, self.encode(entry)) or path.stem != canonical(
            entry["request_id"]
        ):
            raise ValueError("journal mismatch")
        return entry

    def records(self):
        self.mounted()
        for path in sorted(self.directory.iterdir()):
            if path.suffix == ".json":
                yield self.read(path)
            elif path.name != ".journal-id" and not re.fullmatch(
                r"pending-[a-z0-9_]{8}\.part", path.name
            ):
                raise ValueError("unknown journal file")

    def record(self, item):
        entry = dict(
            source_ref=canonical(item["source_ref"]),
            source_revision=item["source_revision"],
            request_id=canonical(item["request_id"]),
            effective_at=item["effective_at"],
        )
        self.mounted()
        path = self.directory / (entry["request_id"] + ".json")
        with tempfile.NamedTemporaryFile(
            dir=self.directory, delete=False, prefix="pending-", suffix=".part"
        ) as stream:
            tmp = Path(stream.name)
            try:
                stream.write(self.encode(entry))
                stream.flush()
                os.fsync(stream.fileno())
            except OSError:
                stream.close()
                tmp.unlink(missing_ok=True)
                raise
        try:
            try:
                os.link(tmp, path)
            except FileExistsError:
                pass
            sync_dir(self.directory)
            if self.read(path) != entry:
                raise ValueError("journal conflict")
        finally:
            tmp.unlink(missing_ok=True)


def check_store(root, tenant):
    store = root / canonical(tenant)
    checked(store)
    marker = store / ".store-id"
    info = checked(marker)
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_size != 36
        or marker.read_text(encoding="ascii") != tenant
    ):
        raise ValueError("wrong object store")
    return store


def erase(root, tenant, source):
    directory = check_store(root, tenant)
    marker = directory / ".store-id"
    for component in ("EVIDENCE_CHECK", canonical(source), "1"):
        if component == "1" and any(p.name != "1" for p in directory.iterdir()):
            raise ValueError("unknown revision")
        directory = directory / component
        try:
            info = checked(directory)
        except FileNotFoundError:
            checked(marker)
            return
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError("unexpected storage layout")
        if component == "1" and set(directory.parent.iterdir()) != {directory}:
            raise ValueError("unknown revision")
    files = list(directory.iterdir())
    for file in files:
        info = checked(file)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("unexpected object")
        if not re.fullmatch(r"incoming-[0-9]+\.part", file.name):
            canonical(file.name)
    for file in files:
        file.unlink(missing_ok=True)
    sync_dir(directory)
    if any(directory.iterdir()) or marker.read_text(encoding="ascii") != tenant:
        raise ValueError("purge incomplete")


RETRYABLE = (
    psycopg.errors.QueryCanceled,
    psycopg.errors.LockNotAvailable,
    psycopg.errors.DeadlockDetected,
    psycopg.errors.SerializationFailure,
)


class Purger:
    def __init__(self, conn, tenant, root, journal, secret):
        self.conn = conn
        self.tenant = canonical(tenant)
        self.root = Path(root).resolve(strict=True)
        archive = Path(journal).resolve(strict=True)
        if (
            archive.is_relative_to(self.root)
            or self.root.is_relative_to(archive)
            or not conn.autocommit
        ):
            raise ValueError("separate stores and autocommit required")
        self.archive = Archive(archive, self.tenant, secret)

    def scope(self):
        self.conn.execute("SET LOCAL statement_timeout='8s'")
        self.conn.execute("SET LOCAL lock_timeout='2s'")
        self.conn.execute("SELECT set_config('app.tenant_id',%s,true)", (self.tenant,))

    def step(self, rid, op):
        return self.conn.execute("SELECT purge_step(%s,%s)", (rid, op)).fetchone()[0]

    def process(self, rid):
        with self.conn.transaction():
            self.scope()
            item = self.step(rid, "prepare")
            if item["status"] != "PURGING":
                return item["status"]
            try:
                if canonical(rid) != canonical(item["request_id"]):
                    raise ValueError("request mismatch")
                prefix = (
                    f"{self.tenant}/EVIDENCE_CHECK/{canonical(item['source_ref'])}/1"
                )
                key = item["object_key"]
                if not isinstance(key, str) or key != (
                    prefix + "/" + canonical(key.split("/")[-1])
                    if item["stored"]
                    else prefix
                ):
                    raise ValueError("unrecognized object key")
                self.archive.record(item)
                erase(self.root, self.tenant, item["source_ref"])
            except (OSError, ValueError):
                return self.step(rid, "failed")["status"]
            return self.step(rid, "verified")["status"]

    def drain(self):
        statuses = []
        try:
            with self.conn.transaction():
                self.scope()
                self.conn.execute("SELECT expire_bindings()")
        except RETRYABLE:
            statuses.append("RETRY")
        with self.conn.transaction():
            self.scope()
            jobs = self.conn.execute(
                "SELECT * FROM purge_pending() LIMIT 32"
            ).fetchall()
        for (rid,) in jobs:
            try:
                statuses.append(self.process(rid))
            except RETRYABLE:
                statuses.append("RETRY")
        return statuses


def serve():
    delay = 1
    while True:
        try:
            with psycopg.connect(
                os.environ["PURGE_DSN"], autocommit=True, connect_timeout=5
            ) as conn:
                purger = Purger(
                    conn,
                    os.environ["EVIDENCE_TENANT"],
                    os.environ["WALLET_OBJECT_ROOT"],
                    os.environ["PURGE_JOURNAL_ROOT"],
                    base64.b64decode(os.environ["PURGE_JOURNAL_KEY"], validate=True),
                )
                while True:
                    statuses = purger.drain()
                    if statuses:
                        print("purge status", sorted(set(statuses)), flush=True)
                    delay = 1
                    time.sleep(5)
        except (psycopg.OperationalError, psycopg.InterfaceError, OSError):
            print("purge dependency unavailable", flush=True)
            time.sleep(delay)
            delay = min(delay * 2, 60)


if __name__ == "__main__":
    serve()
