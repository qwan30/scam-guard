"""Consent-scoped, local-only evidence processor for the sandbox."""

import hashlib
import json
from io import BytesIO
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
import re
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path
from PIL import Image

ALLOWED = {"image/png", "image/jpeg", "text/plain"}
MAX = 10 * 1024 * 1024
STATES = {
    "INITIATED",
    "QUARANTINED",
    "PROCESSING",
    "READY",
    "REJECTED",
    "FAILED",
    "CANCELLED",
}


@dataclass(frozen=True)
class Result:
    evidence_id: str
    status: str
    revision: int
    spans: tuple
    links: tuple
    uncertainty: bool


class EvidenceStore:
    def __init__(self, root: Path):
        self.root = root
        self.raw = root / "quarantine"
        self.ready = root / "ready"
        self.raw.mkdir(parents=True, exist_ok=True)
        self.ready.mkdir(exist_ok=True)
        self.db = sqlite3.connect(root / "state.db", check_same_thread=False)
        self.lock = threading.RLock()
        self.executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="evidence")
        self.db.executescript(
            "CREATE TABLE IF NOT EXISTS evidence(id TEXT PRIMARY KEY,tenant TEXT,consent TEXT,status TEXT,revision INTEGER,sha TEXT,kind TEXT,spans TEXT,links TEXT,uncertain INTEGER)"
        )

        self.db.execute(
            "CREATE TABLE IF NOT EXISTS withdrawn(tenant TEXT,consent TEXT,PRIMARY KEY(tenant,consent))"
        )
        self.db.row_factory = sqlite3.Row

    @contextmanager
    def transaction(self):
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            yield

    def _get(self, eid):
        row = self.db.execute(
            "SELECT id,tenant,consent,status,revision,sha,kind,spans,links,uncertain FROM evidence WHERE id=?",
            (eid,),
        ).fetchone()
        if not row:
            raise KeyError("evidence")
        return row

    def upload(self, evidence_id, tenant, consent, media_type, data):
        if (
            not re.fullmatch(r"[a-z0-9-]{8,80}", evidence_id)
            or not tenant
            or not consent
        ):
            raise ValueError("scope")
        if media_type not in ALLOWED or len(data) > MAX:
            raise ValueError("unsupported evidence")
        digest = hashlib.sha256(data).hexdigest()
        with self.transaction():
            if self.db.execute(
                "SELECT 1 FROM withdrawn WHERE tenant=? AND consent=?",
                (tenant, consent),
            ).fetchone():
                raise PermissionError("withdrawn")
            self.db.execute(
                "INSERT INTO evidence VALUES(?,?,?,'QUARANTINED',1,?,?,'[]','[]',0)",
                (evidence_id, tenant, consent, digest, media_type),
            )
            with (self.raw / ("item-" + evidence_id + ".bin")).open("xb") as stream:
                stream.write(data)
        return self.result(evidence_id, tenant)

    def submit(self, eid, tenant, consent):
        with self.lock:
            row = self._get(eid)
            self._scope(row, tenant)
            if row["consent"] != consent:
                raise PermissionError("consent")
        return self.executor.submit(self.process, eid, tenant, consent)

    def _cancel(self, eid):
        self.db.execute(
            """UPDATE evidence SET status='CANCELLED',revision=revision+1,
          spans='[]',links='[]',uncertain=1 WHERE id=? AND status!='CANCELLED'""",
            (eid,),
        )

    def purge(self, eid, tenant):
        with self.transaction():
            row = self._get(eid)
            self._scope(row, tenant)
            if row["status"] not in ("CANCELLED", "REJECTED"):
                raise ValueError("still active")
            paths = [self.raw / ("item-" + eid + ".bin"), self.ready / (eid + ".png")]
            if not self.db.execute(
                "SELECT 1 FROM evidence WHERE sha=? AND status NOT IN ('CANCELLED','REJECTED')",
                (row["sha"],),
            ).fetchone():
                paths.append(self.raw / (row["sha"] + ".bin"))
            failures = 0
            for path in paths:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    failures += 1
            if failures:
                raise OSError(f"purge pending for {failures} artifacts")

    def cancel(self, eid, tenant):
        with self.transaction():
            row = self._get(eid)
            self._scope(row, tenant)
            if row["status"] not in ("QUARANTINED", "PROCESSING", "CANCELLED"):
                return
            self._cancel(eid)
        self.purge(eid, tenant)

    def revoke_consent(self, tenant, consent):
        with self.transaction():
            self.db.execute(
                "INSERT OR IGNORE INTO withdrawn VALUES(?,?)", (tenant, consent)
            )
            ids = self.db.execute(
                "SELECT id FROM evidence WHERE tenant=? AND consent=?",
                (tenant, consent),
            ).fetchall()
            for (eid,) in ids:
                self._cancel(eid)
        pending = 0
        for (eid,) in ids:
            try:
                self.purge(eid, tenant)
            except OSError:
                pending += 1
        if pending:
            raise OSError(f"purge pending for {pending} items")

    def process(self, eid, tenant, consent):
        with self.transaction():
            row = self._get(eid)
            self._scope(row, tenant)
            if row["consent"] != consent:
                raise PermissionError("consent")
            if row["status"] != "QUARANTINED":
                return self.result(eid, tenant)
            self.db.execute(
                "UPDATE evidence SET status='PROCESSING',revision=revision+1 WHERE id=?",
                (eid,),
            )
        path = self.raw / ("item-" + eid + ".bin")
        spans, links, output = [], [], None
        try:
            if not path.exists():
                path = self.raw / (row["sha"] + ".bin")
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != row["sha"]:
                raise ValueError("digest")
            if row["kind"] == "text/plain":
                text = data.decode()
                spans = [
                    m.group()
                    for m in re.finditer(
                        r"(?i)\b(?:otp|mật khẩu|chuyển khoản|khẩn cấp)\b", text
                    )
                ]
                links = re.findall(r"https?://[^\s<>]{1,200}", text)
                uncertain = not text.strip()
            else:
                with Image.open(BytesIO(data), formats=["PNG", "JPEG"]) as image:
                    if (
                        Image.MIME[image.format] != row["kind"]
                        or image.width * image.height > 16000000
                        or getattr(image, "is_animated", False)
                    ):
                        raise ValueError("image")
                    output = BytesIO()
                    pixels = image.convert("RGB")
                    pixels.info.clear()
                    pixels.save(output, "PNG")
                    uncertain = True
            state = "READY"
        except (ValueError, Image.DecompressionBombError, SyntaxError):
            state = "REJECTED"
        except OSError as error:
            state = "FAILED" if error.errno else "REJECTED"
        with self.transaction():
            current = self._get(eid)
            if (
                current["status"] != "PROCESSING"
                or current["revision"] != row["revision"] + 1
            ):
                return self.result(eid, tenant)
            if state == "READY" and output:
                (self.ready / (eid + ".png")).write_bytes(output.getvalue())
            self.db.execute(
                """UPDATE evidence SET status=?,revision=revision+1,spans=?,links=?,uncertain=? WHERE id=?""",
                (
                    state,
                    json.dumps(spans),
                    json.dumps(links),
                    state != "READY" or uncertain,
                    eid,
                ),
            )
        if state == "REJECTED":
            self.purge(eid, tenant)
        return self.result(eid, tenant)

    def result(self, eid, tenant):
        with self.lock:
            row = self._get(eid)
            self._scope(row, tenant)
            if row["status"] != "READY":
                return Result(eid, row["status"], row["revision"], (), (), True)
            return Result(
                eid,
                row["status"],
                row["revision"],
                tuple(json.loads(row["spans"])),
                tuple(json.loads(row["links"])),
                bool(row["uncertain"]),
            )

    @staticmethod
    def _scope(row, tenant):
        if row["tenant"] != tenant:
            raise PermissionError("tenant")
