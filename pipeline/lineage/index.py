"""Private offline lineage store. The caller supplies an authorized tenant and release digest."""

import hashlib
import json
import re
import shutil
import sqlite3
import tempfile
from collections import deque
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import UUID

SCHEMA = """
CREATE TABLE IF NOT EXISTS nodes(
 tenant TEXT, ref TEXT, revoked INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(tenant,ref)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS edges(
 tenant TEXT, parent TEXT, child TEXT,
 PRIMARY KEY(tenant,parent,child),
 FOREIGN KEY(tenant,parent) REFERENCES nodes(tenant,ref),
 FOREIGN KEY(tenant,child) REFERENCES nodes(tenant,ref)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS inverse ON edges(tenant,child,parent);
CREATE TABLE IF NOT EXISTS corrections(
 tenant TEXT, ticket TEXT, ref TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(tenant,ticket), FOREIGN KEY(tenant,ref) REFERENCES nodes(tenant,ref)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pending(
 tenant TEXT, ref TEXT, cursor TEXT DEFAULT '',
 PRIMARY KEY(tenant,ref), FOREIGN KEY(tenant,ref) REFERENCES nodes(tenant,ref)) WITHOUT ROWID;
"""
INPUTS = {
    "row": {"event"},
    "feature": {"row"},
    "edge": {"row"},
    "snapshot": {"feature", "edge"},
    "decision": {"snapshot"},
    "brief": {"snapshot", "decision"},
    "label": {"decision", "brief"},
    "dataset": {"label", "feature", "edge", "snapshot"},
    "model": {"dataset"},
}


def check(ok):
    if not ok:
        raise ValueError("unavailable or inconsistent lineage")


def bound(n):
    check(type(n) is int and 1 <= n <= 4096)


def kind(ref):
    check(isinstance(ref, str) and re.fullmatch("[a-z]+:[a-zA-Z0-9_.:-]{1,180}", ref))
    return ref.partition(":")[0]


def identifier(value):
    check(str(UUID(value)) == value and UUID(value).int)
    return value


class Index:
    def __init__(self, path, tenant):
        self.tenant = identifier(tenant)
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.executescript(SCHEMA)

    @contextmanager
    def transaction(self, *, write=False, allow_pending=False):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            if not allow_pending:
                check(not self.busy(db))
            yield db

    def busy(self, db):
        return db.execute(
            "SELECT 1 FROM pending WHERE tenant=? LIMIT 1", (self.tenant,)
        ).fetchone()

    def status(self, db, ref):
        kind(ref)
        return db.execute(
            "SELECT revoked FROM nodes WHERE tenant=? AND ref=?", (self.tenant, ref)
        ).fetchone()

    def require_current(self, ref):
        with self.transaction() as db:
            check(self.status(db, ref) == (0,))

    def event(self, ref):
        check(kind(ref) == "event")
        with self.transaction(write=True) as db:
            db.execute(
                "INSERT OR IGNORE INTO nodes(tenant,ref) VALUES(?,?)",
                (self.tenant, ref),
            )
            check(self.status(db, ref) == (0,))

    def derive(self, child, parents):
        with self.transaction(write=True) as db:
            self.derive_in(db, child, parents)

    def derive_in(self, db, child, parents):
        check(db.in_transaction and not self.busy(db))
        bound(len(parents))
        allowed = INPUTS.get(kind(child), set())
        check(not re.match(r"row:[0-9a-f]{64}:", child))
        for parent in parents:
            check(kind(parent) in allowed and self.status(db, parent) == (0,))
        if self.status(db, child):
            check(self.status(db, child) == (0,))
            existing = db.execute(
                "SELECT parent FROM edges WHERE tenant=? AND child=? LIMIT 4097",
                (self.tenant, child),
            )
            check({r[0] for r in existing} == set(parents))
            return
        db.execute("INSERT INTO nodes(tenant,ref) VALUES(?,?)", (self.tenant, child))
        db.executemany(
            "INSERT INTO edges VALUES(?,?,?)",
            ((self.tenant, p, child) for p in set(parents)),
        )

    def trace(self, ref, *, upstream=False, limit=1024):
        bound(limit)
        with self.transaction(allow_pending=True) as db:
            check(self.status(db, ref))
            queue = deque([ref])
            seen = {ref}
            result = []
            sql = (
                "SELECT parent FROM edges WHERE tenant=? AND child=? ORDER BY parent LIMIT ?"
                if upstream
                else "SELECT child FROM edges WHERE tenant=? AND parent=? ORDER BY child LIMIT ?"
            )
            while queue:
                for (item,) in db.execute(
                    sql, (self.tenant, queue.popleft(), limit + 1)
                ):
                    limit -= 1
                    if limit < 0:
                        raise OverflowError("lineage edge budget exceeded")
                    if item not in seen:
                        seen.add(item)
                        result.append(item)
                        queue.append(item)
            return result

    def invalidate(self, db, ref):
        key = (self.tenant, ref)
        if db.execute(
            "UPDATE nodes SET revoked=1 WHERE tenant=? AND ref=? AND revoked=0", key
        ).rowcount:
            db.execute("INSERT INTO pending(tenant,ref) VALUES(?,?)", key)

    def revoke(self, ref, ticket):
        check(re.fullmatch("[a-zA-Z0-9_-]{1,100}", ticket))
        with self.transaction(write=True, allow_pending=True) as db:
            check(self.status(db, ref))
            key = (self.tenant, ticket)
            db.execute(
                "INSERT OR IGNORE INTO corrections(tenant,ticket,ref) VALUES(?,?,?)",
                (*key, ref),
            )
            check(
                db.execute(
                    "SELECT ref FROM corrections WHERE tenant=? AND ticket=?", key
                ).fetchone()
                == (ref,)
            )
            self.invalidate(db, ref)

    def advance(self, limit=256):
        bound(limit)
        with self.transaction(write=True, allow_pending=True) as db:
            work = db.execute(
                "SELECT ref,cursor FROM pending WHERE tenant=? ORDER BY ref LIMIT 1",
                (self.tenant,),
            ).fetchone()
            if not work:
                return True
            ref, cursor = work
            key = (self.tenant, ref)
            children = db.execute(
                "SELECT child FROM edges WHERE tenant=? AND parent=? AND child>? ORDER BY child LIMIT ?",
                (*key, cursor, limit + 1),
            ).fetchall()
            for (child,) in children[:limit]:
                self.invalidate(db, child)
            if len(children) > limit:
                db.execute(
                    "UPDATE pending SET cursor=? WHERE tenant=? AND ref=?",
                    (children[limit - 1][0], *key),
                )
            else:
                db.execute("DELETE FROM pending WHERE tenant=? AND ref=?", key)
            return not self.busy(db)

    def ingest(self, snapshot, grant, release_digest):
        with self.transaction(write=True) as db:
            self.load_origin(db, snapshot, grant, release_digest)

    def load_origin(self, db, snapshot, grant, release_digest, *, release=None):
        shared = db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='releases'"
        ).fetchone()
        if shared:
            check(db.in_transaction and release and kind(release) == "release")
            check(
                db.execute(
                    "SELECT 1 FROM releases WHERE ticket=? AND report=? AND state='released'",
                    (release.removeprefix("release:"), release_digest),
                ).fetchone()
            )
        else:
            check(release is None)
        if release:
            check(kind(release) == "release")
            db.execute(
                "INSERT OR IGNORE INTO nodes(tenant,ref) VALUES(?,?)",
                (self.tenant, release),
            )
            check(self.status(db, release) == (0,))
        raw = (snapshot / "manifest.json").read_bytes()
        check(hashlib.sha256(raw).hexdigest() == release_digest)
        report = json.loads(raw)
        check(
            report["tenant_id"] == grant.tenant == self.tenant
            and report["version"] == grant.version
            and report["manifest_sha256"] == grant.manifest_sha256
        )
        artifact = report["artifacts"]["raw/transfers.jsonl"]
        check(re.fullmatch("[a-f0-9]{64}", artifact))
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / "origin.sqlite"
            shutil.copyfile(snapshot / "origin.sqlite", copy)
            with copy.open("rb") as stream:
                check(
                    hashlib.file_digest(stream, "sha256").hexdigest()
                    == report["artifacts"]["origin.sqlite"]
                )
            with (
                closing(
                    sqlite3.connect(copy.as_uri() + "?mode=ro&immutable=1", uri=True)
                ) as origin,
            ):
                origin.execute("PRAGMA trusted_schema=OFF")
                count = 0
                for intent, line in origin.execute(
                    "SELECT intent,source_line FROM origin"
                ):
                    check(type(line) is int and line > 0)
                    source = f"source:{artifact}:{line}"
                    row = f"row:{release_digest}:{identifier(intent)}"
                    for ref in (source, row):
                        db.execute(
                            "INSERT OR IGNORE INTO nodes(tenant,ref) VALUES(?,?)",
                            (self.tenant, ref),
                        )
                        check(self.status(db, ref) == (0,))
                    db.execute(
                        "INSERT OR IGNORE INTO edges VALUES(?,?,?)",
                        (self.tenant, source, row),
                    )
                    if release:
                        db.execute(
                            "INSERT OR IGNORE INTO edges VALUES(?,?,?)",
                            (self.tenant, release, row),
                        )
                    count += 1
                check(count == report["transfers"] and count > 0)
