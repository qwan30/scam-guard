"""Derived graph for trusted callers that have already authorized tenant scope."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone


def _utc(value):
    if not isinstance(value, datetime) or value.tzinfo != timezone.utc:
        raise ValueError("UTC timestamp required")
    return value.isoformat(timespec="microseconds")


def _identifier(value):
    return isinstance(value, str) and 0 < len(value) <= 256 and bool(value.strip())


@dataclass(frozen=True)
class Edge:
    tenant: str
    source: str
    target: str
    kind: str
    valid_from: datetime
    available_at: datetime
    source_event_id: str
    revision: int = 1
    revoked: bool = False
    occurred_at: datetime | None = None
    valid_to: datetime | None = None

    def __post_init__(self):
        if self.occurred_at is None:
            object.__setattr__(self, "occurred_at", self.valid_from)


class Graph:
    def __init__(self, path, *, scan_limit=10000):
        if type(scan_limit) is not int or not 1 <= scan_limit <= 10000:
            raise ValueError("scan limit")
        self.scan_limit = scan_limit
        self.db = sqlite3.connect(path)
        if self.db.execute("PRAGMA table_info(edges)").fetchall():
            self.db.close()
            raise ValueError(
                "Rebuild legacy graph from canonical events with provenance"
            )
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS edge_versions(
                tenant TEXT, source TEXT, target TEXT, kind TEXT,
                valid_from TEXT NOT NULL, available_at TEXT NOT NULL,
                source_event_id TEXT NOT NULL, revision INTEGER, revoked INTEGER NOT NULL,
                occurred_at TEXT NOT NULL, valid_to TEXT,
                PRIMARY KEY(tenant, source, target, kind, revision)
            ) WITHOUT ROWID;
            CREATE INDEX IF NOT EXISTS by_availability
                ON edge_versions(tenant, source, available_at);
        """)

    def add(self, e):
        if (
            not all(
                map(
                    _identifier,
                    (e.tenant, e.source, e.target, e.kind, e.source_event_id),
                )
            )
            or e.source == e.target
            or type(e.revoked) is not bool
            or type(e.revision) is not int
            or not 1 <= e.revision < 2**63
        ):
            raise ValueError("edge")
        start, available, occurred = map(
            _utc, (e.valid_from, e.available_at, e.occurred_at)
        )
        end = None if e.valid_to is None else _utc(e.valid_to)
        if occurred > available or (end is not None and end <= start):
            raise ValueError("time")
        row = (
            e.tenant,
            e.source,
            e.target,
            e.kind,
            start,
            available,
            e.source_event_id,
            e.revision,
            int(e.revoked),
            occurred,
            end,
        )
        with self.db:
            inserted = self.db.execute(
                "INSERT INTO edge_versions VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                row,
            )
            if not inserted.rowcount:
                stored = self.db.execute(
                    """SELECT * FROM edge_versions WHERE tenant=? AND source=?
                       AND target=? AND kind=? AND revision=?""",
                    (*row[:4], e.revision),
                ).fetchone()
                if stored != row:
                    raise ValueError("conflicting edge revision")

    def neighbors(self, tenant, node, at, depth=2, limit=100):
        return tuple(
            (e.source, e.target, e.kind)
            for e in self.traverse(tenant, node, at, depth, limit)
        )

    def traverse(self, tenant, node, at, depth=2, limit=100):
        cutoff = _utc(at)
        if (
            not _identifier(tenant)
            or not _identifier(node)
            or type(depth) is not int
            or depth not in (1, 2)
            or type(limit) is not int
            or not 1 <= limit <= 1000
        ):
            raise ValueError("bound")
        remaining = self.scan_limit
        seen = {node}
        front = [node]
        out = []
        with self.db:
            self.db.execute("BEGIN")
            for _ in range(depth):
                nxt = []
                for current in front:
                    rows = self.db.execute(
                        """SELECT target, kind, valid_from, available_at, source_event_id,
                                  revision, revoked, occurred_at, valid_to
                           FROM edge_versions INDEXED BY by_availability
                           WHERE tenant=? AND source=? AND available_at<=? LIMIT ?""",
                        (tenant, current, cutoff, remaining + 1),
                    )
                    latest = {}
                    for row in rows:
                        remaining -= 1
                        if remaining < 0:
                            raise OverflowError("graph scan budget")
                        if row[2] > cutoff or row[7] >= cutoff:
                            continue
                        key = row[:2]
                        if key not in latest or row[5] > latest[key][5]:
                            latest[key] = row
                    for key in sorted(latest):
                        (
                            target,
                            kind,
                            start,
                            available,
                            event,
                            rev,
                            revoked,
                            occurred,
                            end,
                        ) = latest[key]
                        if revoked or (end and end <= cutoff):
                            continue
                        if len(out) == limit:
                            raise OverflowError("graph result budget")
                        if target not in seen:
                            seen.add(target)
                            nxt.append(target)
                        parse = datetime.fromisoformat
                        out.append(
                            Edge(
                                tenant,
                                current,
                                target,
                                kind,
                                parse(start),
                                parse(available),
                                event,
                                rev,
                                False,
                                parse(occurred),
                                parse(end) if end else None,
                            )
                        )
                front = nxt
        return tuple(out)
