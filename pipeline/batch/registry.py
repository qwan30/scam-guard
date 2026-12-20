"""Private sandbox registry. Only the service account can access the vault."""

import hashlib
import json
import sqlite3
import time
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass

from cryptography.exceptions import InvalidSignature

from pipeline.lineage.index import Index, SCHEMA
from pipeline.batch.publish import Grant, Rejected, decode, digest, publish, require


@dataclass(frozen=True)
class Approval:
    grant: Grant
    operator: str
    expires: int
    transfers: int
    accounts: int
    max_duplicate_ppm: int
    max_late_ppm: int
    max_missing_ppm: int
    source: str = "SentinelPaySim"
    purpose: str = "sandbox-replay"
    rights: str = "project-synthetic-v1"

    def message(self, action="stage"):
        return json.dumps(
            ["wp03-v1", asdict(self), action], sort_keys=True, separators=(",", ":")
        ).encode()

    @property
    def ticket(self):
        return hashlib.sha256(self.message()).hexdigest()

    @property
    def dataset(self):
        return json.dumps([self.grant.tenant, self.source, self.grant.version])

    def check(self, report):
        n = report["transfers"]
        require(
            n == self.transfers and report["accounts"] == self.accounts, "distribution"
        )
        for field, limit, total in (
            ("duplicates", self.max_duplicate_ppm, n + report["duplicates"]),
            ("late", self.max_late_ppm, n),
            ("missing_evidence", self.max_missing_ppm, n),
        ):
            require(
                type(limit) is int
                and 0 <= limit <= 1000000
                and report[field] * 1000000 <= limit * total,
                "distribution",
            )


class Registry:
    def __init__(self, root, owners):
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.root = root
        self.owners = dict(owners)
        self.path = self.root / "registry.sqlite"
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript(SCHEMA)
        with self.transaction() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS audit(ticket TEXT, at INTEGER, outcome TEXT)"
            )
            db.execute("CREATE INDEX IF NOT EXISTS tickets ON audit(ticket)")
            db.execute("""CREATE TABLE IF NOT EXISTS releases(
                dataset TEXT PRIMARY KEY, ticket TEXT UNIQUE, state TEXT NOT NULL,
                report TEXT, document BLOB, source_signature BLOB, owner_signature BLOB, withdrawal BLOB)""")

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            yield db

    def verify(self, a, signature, action="stage"):
        try:
            self.owners[a.grant.tenant].verify(signature, a.message(action))
        except (InvalidSignature, KeyError, TypeError) as exc:
            raise Rejected("owner_signature") from exc

    def authorize(self, a, actor):
        require(
            a.source == "SentinelPaySim"
            and a.purpose == "sandbox-replay"
            and a.rights == "project-synthetic-v1",
            "rights",
        )
        require(
            a.operator
            and actor == a.operator
            and type(a.expires) is int
            and a.expires > time.time(),
            "operator",
        )

    def state(self, db, a):
        row = db.execute(
            "SELECT ticket,state,report FROM releases WHERE dataset=?", (a.dataset,)
        ).fetchone()
        if not row:
            return None, None
        require(row[1] != "revoked", "revoked")
        require(row[0] == a.ticket, "version_conflict")
        return row[1:]

    def audit(self, db, a, outcome):
        db.execute(
            "INSERT INTO audit VALUES(?,?,?)", (a.ticket, time.time_ns(), outcome)
        )

    def history(self, a):
        with self.transaction() as db:
            return [
                r[0]
                for r in db.execute(
                    "SELECT outcome FROM audit WHERE ticket=? ORDER BY rowid",
                    (a.ticket,),
                )
            ]

    def stage(self, source, a, signature, actor):
        try:
            self.verify(a, signature)
            self.authorize(a, actor)
            with self.transaction() as db:
                self.state(db, a)
            path = publish(source, self.root / "private" / a.ticket, a.grant)
            raw = (path / "manifest.json").read_bytes()
            a.check(decode(raw))
            h = hashlib.sha256(raw).hexdigest()
            with self.transaction() as db:
                self.authorize(a, actor)
                state, prior = self.state(db, a)
                if state:
                    require(h == prior, "corrupt_snapshot")
                else:
                    db.execute(
                        "INSERT INTO releases VALUES(?,?,'staged',?,?,?,NULL,NULL)",
                        (a.dataset, a.ticket, h, a.message(), signature),
                    )
                    self.audit(db, a, "staged")
            return h
        except Rejected as exc:
            with self.transaction() as db:
                self.audit(db, a, str(exc))
            raise

    def inspect(self, a, h):
        path = (
            self.root
            / "private"
            / a.ticket
            / "published"
            / "sentinel"
            / a.grant.tenant
            / a.grant.version
        )
        raw = (path / "manifest.json").read_bytes()
        require(hashlib.sha256(raw).hexdigest() == h, "corrupt_snapshot")
        artifacts = decode(raw)["artifacts"]
        require(
            {p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file()}
            == set(artifacts) | {"manifest.json"},
            "corrupt_snapshot",
        )
        require(
            all(
                digest(path / name) == expected for name, expected in artifacts.items()
            ),
            "corrupt_snapshot",
        )
        return path

    def release(self, a, signature, actor):
        with self.transaction() as db:
            self.authorize(a, actor)
            state, h = self.state(db, a)
            require(state, "not_staged")
            self.verify(a, signature, h)
            self.inspect(a, h)
            self.authorize(a, actor)
            if state == "staged":
                db.execute(
                    "UPDATE releases SET state='released',owner_signature=? WHERE ticket=?",
                    (signature, a.ticket),
                )
                self.audit(db, a, "released")

    def resolve(self, a, actor):
        with self.transaction() as db:
            return self._resolve(db, a, actor)

    def _resolve(self, db, a, actor):
        self.authorize(a, actor)
        state, h = self.state(db, a)
        require(state == "released", "unreleased")
        source, owner = db.execute(
            "SELECT source_signature,owner_signature FROM releases WHERE ticket=?",
            (a.ticket,),
        ).fetchone()
        self.verify(a, source)
        self.verify(a, owner, h)
        path = self.inspect(a, h)
        self.authorize(a, actor)
        return path, h

    def ingest(self, a, actor):
        self.authorize(a, actor)
        index = Index(self.path, a.grant.tenant)
        with self.transaction() as db:
            path, h = self._resolve(db, a, actor)
            require(not index.busy(db), "correction_pending")
            index.load_origin(db, path, a.grant, h, release="release:" + a.ticket)
            self.authorize(a, actor)
            return h

    def revoke(self, a, signature):
        self.verify(a, signature, "revoke")
        index = Index(self.path, a.grant.tenant)
        with self.transaction() as db:
            row = db.execute(
                "SELECT ticket,state FROM releases WHERE dataset=?", (a.dataset,)
            ).fetchone()
            if row:
                require(row[0] == a.ticket, "version_conflict")
                if row[1] == "revoked":
                    return
            db.execute(
                """INSERT INTO releases(dataset,ticket,state,document,withdrawal)
                VALUES(?,?,'revoked',?,?) ON CONFLICT(dataset) DO UPDATE SET state='revoked',withdrawal=excluded.withdrawal""",
                (a.dataset, a.ticket, a.message(), signature),
            )
            index.invalidate(db, "release:" + a.ticket)
            self.audit(db, a, "revoked")
