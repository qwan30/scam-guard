"""Private, signed synthetic replay cache. Live wallet keys are never touched."""

import hashlib
import json
import time
from datetime import datetime

from pipeline.batch.publish import require
from pipeline.features.windows import Attempt, LIMIT, canonical, from_snapshot, offline
from pipeline.lineage.index import Index

TTL = 3600


def cache_key(ticket, sender, digest):
    return f"replay:attempts:v1:{ticket}:{sender}:{digest}"


def encode(rows):
    return json.dumps(
        sorted(
            [
                [
                    r.intent_id,
                    r.event_time.isoformat(),
                    r.available_at.isoformat(),
                    r.amount_vnd,
                ]
                for r in rows
            ]
        ),
        separators=(",", ":"),
    ).encode()


class Replay:
    def __init__(self, registry, cache, approval, actor):
        self.registry = registry
        self.cache = cache
        self.approval = approval
        self.actor = actor
        self.index = Index(registry.path, approval.grant.tenant)
        with registry.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS replay_windows(
                ticket TEXT, sender TEXT, digest TEXT NOT NULL,
                PRIMARY KEY(ticket,sender)) WITHOUT ROWID""")

    def _current(self, db):
        a = self.approval
        self.registry.authorize(a, self.actor)
        state, h = self.registry.state(db, a)
        require(state == "released", "unreleased")
        source, owner = db.execute(
            "SELECT source_signature,owner_signature FROM releases WHERE ticket=?",
            (a.ticket,),
        ).fetchone()
        self.registry.verify(a, source)
        self.registry.verify(a, owner, h)
        require(
            not self.index.busy(db)
            and self.index.status(db, "release:" + a.ticket) == (0,),
            "lineage",
        )
        return h

    def build(self):
        a = self.approval
        h = self.registry.ingest(a, self.actor)
        path, verified = self.registry.resolve(a, self.actor)
        require(h == verified, "release_digest")
        grouped = {}
        for row in from_snapshot(path, a.grant, h):
            rows = grouped.setdefault(row.sender_id, [])
            require(len(rows) < LIMIT, "sender_capacity")
            rows.append(row)
        require(sum(map(len, grouped.values())) == a.transfers, "incomplete")
        payloads = {sender: encode(rows) for sender, rows in grouped.items()}
        pins = [
            (a.ticket, sender, hashlib.sha256(data).hexdigest())
            for sender, data in payloads.items()
        ]
        with self.registry.transaction() as db:
            require(self._current(db) == h, "release_digest")
            for sender, rows in grouped.items():
                self.index.derive_in(
                    db,
                    f"feature:{a.ticket}:{sender}",
                    [f"row:{h}:{r.intent_id}" for r in rows],
                )
            db.executemany("INSERT OR REPLACE INTO replay_windows VALUES(?,?,?)", pins)
            self.registry.authorize(a, self.actor)
        for ticket, sender, digest in pins:
            deadline = min(a.expires, int(time.time()) + TTL)
            require(
                self.cache.eval(
                    """
                if redis.call('EXISTS', KEYS[2]) == 1 or tonumber(redis.call('TIME')[1]) >= tonumber(ARGV[2]) then
                    return 0
                end
                redis.call('SET', KEYS[1], ARGV[1], 'EXAT', ARGV[2])
                return 1
                """,
                    2,
                    cache_key(ticket, sender, digest),
                    cache_key(ticket, sender, digest) + ":blocked",
                    payloads[sender],
                    deadline,
                ),
                "cache_write",
            )
        with self.registry.transaction() as db:
            require(self._current(db) == h, "release_digest")
            for _, sender, _ in pins:
                require(
                    self.index.status(db, f"feature:{a.ticket}:{sender}") == (0,),
                    "revoked_feature",
                )
        return len(pins)

    def read(self, sender, decision):
        sender = canonical(sender)
        a = self.approval
        feature = f"feature:{a.ticket}:{sender}"
        with self.registry.transaction() as db:
            self._current(db)
            pin = db.execute(
                "SELECT digest FROM replay_windows WHERE ticket=? AND sender=?",
                (a.ticket, sender),
            ).fetchone()
            require(pin and self.index.status(db, feature) == (0,), "missing_feature")
        data = self.cache.get(cache_key(a.ticket, sender, pin[0]))
        require(
            data and hashlib.sha256(data).hexdigest() == pin[0], "cache_unavailable"
        )
        rows = (
            Attempt(
                a.grant.tenant,
                sender,
                intent,
                datetime.fromisoformat(event),
                datetime.fromisoformat(available),
                amount,
            )
            for intent, event, available, amount in json.loads(data)
        )
        result = offline(rows, a.grant.tenant, sender, decision)
        with self.registry.transaction() as db:
            self._current(db)
            require(self.index.status(db, feature) == (0,), "revoked_feature")
            self.registry.authorize(a, self.actor)
            return result

    def purge(self, limit=128):
        """Service maintenance. Remove permanently invalid pins after a safe Redis delete."""
        require(type(limit) is int and 1 <= limit <= 512, "limit")
        a = self.approval
        with self.registry.transaction() as db:
            rows = db.execute(
                """
                SELECT w.sender,w.digest FROM replay_windows w
                JOIN releases r ON r.ticket=w.ticket
                JOIN nodes n ON n.tenant=? AND n.ref='feature:'||w.ticket||':'||w.sender
                WHERE w.ticket=? AND r.dataset=? AND (r.state='revoked' OR n.revoked=1)
                ORDER BY w.sender LIMIT ?
            """,
                (a.grant.tenant, a.ticket, a.dataset, limit),
            ).fetchall()
        if rows:
            for sender, digest in rows:
                key = cache_key(a.ticket, sender, digest)
                self.cache.eval(
                    """
                    redis.call('SET', KEYS[2], '1', 'EXAT', ARGV[1])
                    return redis.call('DEL', KEYS[1])
                """,
                    2,
                    key,
                    key + ":blocked",
                    a.expires,
                )
            with self.registry.transaction() as db:
                db.executemany(
                    "DELETE FROM replay_windows WHERE ticket=? AND sender=? AND digest=?",
                    ((a.ticket, s, d) for s, d in rows),
                )
        return len(rows)
