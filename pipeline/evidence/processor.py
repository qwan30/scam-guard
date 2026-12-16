"""Consent-scoped, local-only evidence processor for the sandbox."""

import hashlib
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
        path = self.raw / (digest + ".bin")
        path.write_bytes(data)
        with self.lock:
            self.db.execute(
                "INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    evidence_id,
                    tenant,
                    consent,
                    "QUARANTINED",
                    1,
                    digest,
                    media_type,
                    "[]",
                    "[]",
                    0,
                ),
            )
            self.db.commit()
        return Result(evidence_id, "QUARANTINED", 1, (), (), False)

    def submit(self, eid, tenant, consent):
        with self.lock:
            row = self._get(eid)
            self._scope(row, tenant)
        return self.executor.submit(self.process, eid, tenant, consent)

    def cancel(self, eid, tenant):
        with self.lock:
            row = self._get(eid)
            self._scope(row, tenant)
            self.db.execute(
                "UPDATE evidence SET status='CANCELLED',revision=revision+1 WHERE id=? AND status IN ('QUARANTINED','PROCESSING')",
                (eid,),
            )
            self.db.commit()

    def revoke_consent(self, tenant, consent):
        with self.lock:
            self.db.execute(
                "UPDATE evidence SET revision=revision+1,status='CANCELLED' WHERE tenant=? AND consent=? AND status NOT IN ('REJECTED','CANCELLED')",
                (tenant, consent),
            )
            self.db.commit()

    def process(self, eid, tenant, consent):
        with self.lock:
            row = self._get(eid)
            self._scope(row, tenant)
            if row[2] != consent:
                raise PermissionError("consent")
            if row[3] != "QUARANTINED":
                return self.result(eid, tenant)
            self.db.execute(
                "UPDATE evidence SET status='PROCESSING' WHERE id=?", (eid,)
            )
            self.db.commit()
        path = self.raw / (row[5] + ".bin")
        try:
            spans = ()
            links = ()
            uncertain = False
            if row[6] in ("image/png", "image/jpeg"):
                with Image.open(path) as image:
                    if image.width < 32 or image.height < 32:
                        uncertain = True
                    image.load()
                    image.convert("RGB").save(
                        self.ready / (eid + ".png"), "PNG", exif=b""
                    )
            else:
                text = path.read_text(encoding="utf-8", errors="strict")
                spans = tuple(
                    m.group(0)
                    for m in re.finditer(
                        r"(?i)\b(?:otp|mật khẩu|chuyển khoản|khẩn cấp)\b", text
                    )
                )
                links = tuple(re.findall(r"https?://[^\s<>]{1,200}", text))
                uncertain = not bool(text.strip())
            with self.lock:
                current = self._get(eid)
                if current[3] == "CANCELLED" or current[2] != consent:
                    return self.result(eid, tenant)
                import json

                self.db.execute(
                    "UPDATE evidence SET status='READY',spans=?,links=?,uncertain=? WHERE id=?",
                    (
                        json.dumps(spans, ensure_ascii=False),
                        json.dumps(links),
                        uncertain,
                        eid,
                    ),
                )
                self.db.commit()
            return self.result(eid, tenant)
        except Exception:
            with self.lock:
                self.db.execute(
                    "UPDATE evidence SET status='REJECTED',revision=revision+1 WHERE id=?",
                    (eid,),
                )
                self.db.commit()
            return self.result(eid, tenant)

    def result(self, eid, tenant):
        import json

        row = self._get(eid)
        self._scope(row, tenant)
        return Result(
            row[0],
            row[3],
            row[4],
            tuple(json.loads(row[7])),
            tuple(json.loads(row[8])),
            bool(row[9]),
        )

    @staticmethod
    def _scope(row, tenant):
        if row[1] != tenant:
            raise PermissionError("tenant")
