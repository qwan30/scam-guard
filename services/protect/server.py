"""Single-user loopback gateway for the disposable sandbox wallet."""

import base64
import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid4, uuid5

import requests
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

if __package__:
    from .payee import payee
    from .scam import check, link
    from .url_scan import UrlScanError, UrlScanner
else:
    from payee import payee
    from scam import check, link
    from url_scan import UrlScanError, UrlScanner

ROOT = Path(__file__).parent
ASSETS = {
    "/": ("index.html", "text/html"),
    "/checks.js": ("checks.js", "text/javascript"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}
NAMES = ["An", "Bình", "Chi", "Dũng", "Giang", "Hà", "Lan", "Minh"]
RECIPIENTS = {
    f"40000000-0000-4000-8000-{n:012d}": f"{name} · •••• {n:04d}"
    for n, name in enumerate(NAMES, 1)
}
TERMINAL = {"POSTED", "CANCELLED", "EXPIRED", "DENIED"}


def parse_ca_setting(raw):
    if raw is None:
        return True
    value = raw.strip()
    lowered = value.lower()
    if lowered in {"true", "yes", "on", "1"}:
        return True
    if lowered in {"false", "no", "off", "0"}:
        return False
    if value:
        return value
    raise ValueError("PROTECT_CA must be true, false, or a CA bundle path")


def parse_session_duration(raw, name, default):
    if raw is None:
        return default
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a positive number") from None
    if not 0 < value <= 86_400:
        raise ValueError(f"{name} must be between 0 and 86400 seconds")
    return value


class Recovery:
    def __init__(self, path, key, wallet):
        if len(key) != 32:
            raise ValueError("Expected a 32-byte recovery key")
        self.cipher = AESGCM(key)
        self.scope = hashlib.sha256(
            json.dumps(["protect-v1", wallet.url, wallet.token]).encode()
        ).digest()
        name = os.fsdecode(path)
        if not name.strip() or name == ":memory:" or name.startswith("file:"):
            raise ValueError("Recovery requires a persistent file")
        self.db = sqlite3.connect(
            Path(name).absolute(), timeout=0, check_same_thread=False
        )
        try:
            self.db.execute("PRAGMA locking_mode=EXCLUSIVE")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("BEGIN EXCLUSIVE")
            existing = self.db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='recovery'"
            ).fetchone()
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS recovery (id INTEGER PRIMARY KEY CHECK(id=1), payload BLOB NOT NULL)"
            )
            row = self.db.execute("SELECT payload FROM recovery WHERE id=1").fetchone()
            if existing and not row:
                raise ValueError("Missing recovery checkpoint")
            if row:
                blob = row[0]
                data = json.loads(self.cipher.decrypt(blob[:12], blob[12:], self.scope))
                wallet.payee = data.get("payee", wallet.payee)
                wallet.scam = data.get("scam", wallet.scam)
                wallet.active = data["active"]
                wallet.pending = data["pending"]
                wallet.completion = data["completion"]
                wallet.supplements = data["supplements"]
                wallet.reports = {tuple(k): v for k, v in data["reports"]}
                wallet.appeals = {tuple(k): v for k, v in data["appeals"]}
                for item in (
                    wallet.scam,
                    *wallet.supplements.values(),
                    *wallet.reports.values(),
                ):
                    if "nonce" in item:
                        item["nonce"] = UUID(item["nonce"])
            self.save(wallet)
        except Exception:
            self.db.close()
            raise

    def save(self, wallet):
        data = dict(
            payee=wallet.payee,
            scam=wallet.scam,
            active=wallet.active,
            pending=wallet.pending,
            completion=wallet.completion,
            supplements=wallet.supplements,
            reports=list(wallet.reports.items()),
            appeals=list(wallet.appeals.items()),
        )
        nonce = secrets.token_bytes(12)
        blob = nonce + self.cipher.encrypt(
            nonce, json.dumps(data, default=str).encode(), self.scope
        )
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO recovery VALUES (1,?)", (blob,))


class Wallet:
    def __init__(self, url, token, *, verify=True):
        if not re.fullmatch(r"https?://127\.0\.0\.1:[0-9]{1,5}/api/v1", url):
            raise ValueError("Loopback Core required")
        if verify is not True and not (isinstance(verify, str) and verify):
            raise ValueError("TLS verification required")
        self.scam = dict(generation=str(uuid4()))
        self.payee = dict(generation=str(uuid4()))
        self.supplements = {}
        self.url = url
        self.token = token
        self.lock = threading.Lock()
        self.appeals = {}
        self.reports = {}
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.verify = verify
        self.active = None
        self.pending = None
        self.completion = None
        self.recovery = None
        self.trace_id = None

    def checkpoint(self):
        if self.recovery:
            self.recovery.save(self)

    def trace_headers(self):
        trace = (
            self.trace_id
            if re.fullmatch(r"[0-9a-f]{32}", self.trace_id or "")
            else uuid4().hex
        )
        return {
            "X-Request-ID": trace,
            "traceparent": f"00-{trace}-{uuid4().hex[:16]}-01",
        }

    def core(self, path, command=None):
        headers = {
            "Authorization": "Bearer " + self.token,
        }
        headers.update(self.trace_headers())
        body = None
        if command:
            self.checkpoint()
            key, tag, body = command
            headers["Idempotency-Key"] = key
            if tag:
                headers["If-Match"] = tag
        return self.session.request(
            "POST" if command else "GET",
            (
                self.url.removesuffix("/api/v1")
                if path.startswith("/internal/")
                else self.url
            )
            + path,
            headers=headers,
            json=body,
            timeout=15,
            allow_redirects=False,
        )

    def status(self):
        response = self.core("/transfers/" + self.active["id"])
        response.raise_for_status()
        return response

    def notifications(self, data):
        route = "/me/notifications"
        cursor = data.get("cursor", "")
        if not isinstance(cursor, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{0,128}", cursor
        ):
            raise ValueError()
        if data["action"] == "ack":
            if not isinstance(data.get("notification"), str):
                raise ValueError()
            item = UUID(data["notification"])
            version = data["version"]
            if type(version) is not int or not 1 <= version <= 9007199254740991:
                raise ValueError()
            command = (str(uuid5(item, f"ack/{version}")), f'"{version}"', None)
            response = self.core(f"{route}/{item}/ack", command)
            if response.status_code != 200:
                return {"error": response.json()["error_code"]}
        page = self.core(route + "?limit=5" + ("&cursor=" + cursor if cursor else ""))
        page.raise_for_status()
        return page.json()

    @staticmethod
    def image(data):
        media = data["media"]
        if data.get("consent") is not True or media not in ("image/png", "image/jpeg"):
            raise ValueError()
        raw = base64.b64decode(data["content"], validate=True)
        magic = bytes.fromhex("89504e470d0a1a0a" if media == "image/png" else "ffd8ff")
        if not raw.startswith(magic) or len(raw) > 10_000_000:
            raise ValueError()
        return media, raw, hashlib.sha256(raw).hexdigest()

    def upload_image(self, item, data):
        return self.store_image(item, *self.image(data))

    def store_image(self, item, media, raw, digest):
        if item.setdefault("digest", digest) != digest:
            return {"error": "FILE_MISMATCH"}
        nonce = item.setdefault("nonce", uuid4())
        if "consent" not in item:
            grant = self.core(
                "/consents",
                (str(nonce), None, dict(purpose="EVIDENCE_CHECK", policy_version="1")),
            )
            if grant.status_code != 201:
                return {"error": grant.json()["error_code"]}
            item["consent"] = str(UUID(grant.json()["id"]))
        if not item.get("stored"):
            body = dict(
                media_type=media,
                consent_id=item["consent"],
                sha256=digest,
                size_bytes=len(raw),
            )
            init = self.core(
                "/evidence/uploads", (str(uuid5(nonce, "upload")), None, body)
            )
            if init.status_code != 201:
                return {"error": init.json()["error_code"]}
            cap = init.json()
            eid = str(UUID(cap["id"]))
            url = cap["upload_url"]
            prefix = self.url.removesuffix("/api/v1") + f"/object-upload/{eid}/"
            if not re.fullmatch(re.escape(prefix) + r"[A-Za-z0-9_-]{32,128}", url):
                raise ValueError()
            item["eid"] = eid
            self.checkpoint()
            result = self.session.put(
                url,
                data=raw,
                headers={
                    "Content-Type": media,
                    "Authorization": "Bearer " + self.token,
                    **self.trace_headers(),
                },
                timeout=15,
                allow_redirects=False,
            )
            if result.status_code == 410:
                return {"error": "RESOURCE_EXPIRED"}
            if result.status_code != 204 and result.status_code not in (403, 409):
                return {"error": "UPLOAD_FAILED"}
            item["stored"] = result.status_code == 204
        complete = self.core(
            "/evidence/" + item["eid"] + "/complete",
            (str(uuid5(nonce, "complete")), '"1"', dict(sha256=digest)),
        )
        if complete.status_code != 202:
            return {"error": complete.json()["error_code"]}
        item["submitted"] = True

    def withdraw_image(self, item):
        if "consent" in item:
            route = "/consents/" + item["consent"]
            revoke = self.core(
                route + "/withdraw",
                (str(uuid5(item["nonce"], "withdraw")), '"1"', None),
            )
            if revoke.status_code in (409, 410, 412):
                current = self.core(route)
                if (
                    current.status_code == 200
                    and current.json()["status"] == "WITHDRAWN"
                ):
                    revoke = current
        else:
            revoke = self.core(
                "/internal/protect/cancel-evidence-grant",
                (str(item["nonce"]), None, None),
            )
        return revoke

    def supplement(self, data):
        if not self.url.startswith("https://"):
            return {"error": "TLS_REQUIRED"}
        rid = str(UUID(str(data["request"])))
        step = data["step"]
        detail = self.core("/internal/protect/evidence-requests/" + rid)
        if detail.status_code != 200:
            return {"error": detail.json()["error_code"]}
        request = detail.json()
        if request["id"] != rid or request["purpose"] != "EVIDENCE_CHECK":
            raise ValueError()
        item = self.supplements.setdefault(rid, {})
        opened = request["status"] == "OPEN" and not request["overdue"]
        state = (
            "EXPIRED"
            if request["status"] == "OPEN" and not opened
            else request["status"]
        )
        if step == "status" and item.get("pending"):
            step = item["pending"]
        if step == "withdraw" and item.get("nonce"):
            item["pending"] = "withdraw"
            revoke = self.withdraw_image(item)
            if revoke.status_code != 200:
                if 400 <= revoke.status_code < 500:
                    item.pop("pending", None)
                return {"error": revoke.json()["error_code"]}
            item.clear()
            item["withdrawn"] = True
        elif opened and step == "upload" and not item.get("submitted"):
            item.pop("withdrawn", None)
            failure = self.upload_image(item, data)
            if failure:
                return failure
        elif step not in ("status", "send", "decline", "withdraw", "upload"):
            raise ValueError()
        if opened:
            state = "WITHDRAWN" if item.get("withdrawn") else "NEW"
            if item.get("submitted") and step != "decline":
                current = self.core("/evidence/" + item["eid"])
                if current.status_code in (403, 404, 410):
                    check = self.core("/consents/" + item["consent"])
                    if (
                        check.status_code == 200
                        and check.json()["status"] == "WITHDRAWN"
                    ):
                        item.clear()
                        item["withdrawn"] = True
                        state = "WITHDRAWN"
                    else:
                        state = "REJECTED"
                elif current.status_code != 200:
                    return {"error": current.json()["error_code"]}
                else:
                    state = {
                        "READY": "READY",
                        "FAILED": "REJECTED",
                        "REJECTED": "REJECTED",
                    }.get(current.json()["status"], "PROCESSING")
            elif item.get("digest"):
                state = "RETRY"
        if step == "send" and state in ("WITHDRAWN", "REJECTED"):
            item.pop("pending", None)
            step = "status"
        if step in ("send", "decline") and (opened or item.get("pending") == step):
            if step == "send":
                if not item.get("submitted") or (opened and state != "READY"):
                    return {"error": "STATE_CONFLICT"}
                body = dict(consent_id=item["consent"], evidence_ids=[item["eid"]])
                suffix = "responses"
            else:
                body = None
                suffix = "decline"
            item["pending"] = step
            key = str(
                uuid5(item["nonce"], "send/" + rid)
                if step == "send"
                else uuid5(UUID(rid), step)
            )
            response = self.core(
                f"/evidence-requests/{rid}/{suffix}", (key, '"1"', body)
            )
            if response.status_code != 200:
                if 400 <= response.status_code < 500:
                    item.pop("pending", None)
                return {"error": response.json()["error_code"]}
            state = response.json()["status"]
            item.pop("pending", None)
            opened = False
        if item.get("withdrawn") and state == "FULFILLED":
            state = "WITHDRAWN"
        if state == "CANCELLED":
            state = "CLOSED"
        return dict(
            state=state,
            deadline=request["deadline"],
            can_withdraw=bool(item.get("nonce")),
            can_decline=opened,
            can_upload=opened and not item.get("submitted"),
        )

    def report(self, action, data):
        if action == "report-read":
            rid = str(UUID(str(data["report"])))
            response = self.core("/reports/" + rid)
            if response.status_code != 200:
                return {"error": response.json()["error_code"]}
            return response.json()
        subject = str(UUID(str(data["subject"])))
        reason = data["reason"]
        if reason not in ("SUSPECTED_SCAM", "IMPERSONATION", "URGENT_PAYMENT"):
            raise ValueError()
        identity = (subject, reason)
        if (
            identity not in self.reports
            and subject not in RECIPIENTS
            and (not self.active or subject != self.active["id"])
        ):
            raise ValueError()
        if data.keys() - {
            "action",
            "subject",
            "reason",
            "attachment",
            "media",
            "content",
            "consent",
        }:
            raise ValueError()
        if type(data.get("attachment", False)) is not bool:
            raise ValueError()
        image = None
        if data.keys() & {"media", "content", "consent"}:
            if not self.url.startswith("https://"):
                return {"error": "TLS_REQUIRED"}
            if data.get("attachment") is False:
                raise ValueError()
            image = self.image(data)
        entry = self.reports.get(identity)
        if entry is None:
            if data.get("attachment") and not image:
                return {"error": "FILE_REQUIRED"}
            entry = dict(key=str(uuid4()))
            if image:
                entry["digest"] = image[2]
            self.reports[identity] = entry
        if (image and entry.get("digest") != image[2]) or (
            data.get("attachment") and "digest" not in entry
        ):
            return {"error": "FILE_MISMATCH"}
        if "receipt" in entry:
            return self.report("report-read", dict(report=entry["receipt"]))
        if data.get("attachment") is False and "digest" in entry:
            return {"error": "FILE_MISMATCH"}
        body = dict(subject_ref=subject, reason_code=reason)
        if "digest" in entry:
            if not entry.get("submitted"):
                if not image:
                    return {"error": "FILE_REQUIRED"}
                failure = self.store_image(entry, *image)
                if failure == {"error": "RESOURCE_EXPIRED"}:
                    self.reports.pop(identity)
                    return {"error": "EVIDENCE_UNAVAILABLE", "rejected": True}
                if failure:
                    return failure
            if not entry.get("sending"):
                evidence = self.core("/evidence/" + entry["eid"])
                if evidence.status_code in (403, 404, 410):
                    self.reports.pop(identity)
                    return {"error": "EVIDENCE_UNAVAILABLE", "rejected": True}
                if evidence.status_code != 200:
                    return {"error": evidence.json()["error_code"]}
                state = evidence.json()["status"]
                if state in ("REJECTED", "FAILED", "DELETED", "EXPIRED"):
                    self.reports.pop(identity)
                    return {"error": "EVIDENCE_UNAVAILABLE", "rejected": True}
                if state != "READY":
                    return {"pending": True}
                entry["sending"] = True
            body["evidence_ids"] = [entry["eid"]]
        response = self.core("/reports", (entry["key"], None, body))
        if response.status_code != 201:
            code = response.json()["error_code"]
            if code in ("STATE_CONFLICT", "MALFORMED_REQUEST", "RESOURCE_NOT_FOUND"):
                self.reports.pop(identity, None)
                return {"error": code, "rejected": True}
            return {"error": code}
        result = response.json()
        entry["receipt"] = str(UUID(result["id"]))
        return result

    def submit_incident(self, data):
        if not self.active or data.get("id") != self.active["id"]:
            return {"error": "STATE_CONFLICT"}
        current = self.status()
        if current.json()["state"] != "POSTED":
            return {"error": "STATE_CONFLICT"}
        if current.headers["ETag"] != data.get("version"):
            return {"error": "VERSION_CONFLICT"}
        transfer = self.active["id"]
        key = str(uuid5(UUID(transfer), "incident/SUSPECTED_SCAM"))
        payload = {"transfer_ids": [transfer], "reason_code": "SUSPECTED_SCAM"}
        self.active["incidentPending"] = True
        response = self.core("/incidents", (key, None, payload))
        result = response.json()
        if response.status_code != 201:
            if result["error_code"] in ("STATE_CONFLICT", "MALFORMED_REQUEST"):
                self.active.pop("incidentPending")
                return {"error": result["error_code"], "rejected": True}
            return {"error": result["error_code"]}
        self.active["incident"] = result["id"]
        self.active.pop("incidentPending")
        return result

    def read_incident(self, data):
        ref = data.get("incident")
        cursor = data.get("cursor", "")
        if (
            not isinstance(ref, str)
            or not isinstance(cursor, str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{0,128}", cursor)
        ):
            raise ValueError()
        path = "/incidents/" + str(UUID(ref))
        detail = self.core(path)
        if detail.status_code != 200:
            return {"error": detail.json()["error_code"]}
        page = self.core(
            path + "/timeline?limit=10" + ("&cursor=" + cursor if cursor else "")
        )
        page.raise_for_status()
        if page.headers["ETag"] != detail.headers["ETag"]:
            return {"error": "VERSION_CONFLICT"}
        return {"incident": detail.json(), "timeline": page.json()}

    def appeal(self, action, data):
        resource = data.get("resource")
        if not isinstance(resource, str):
            raise ValueError()
        resource = str(UUID(resource))
        if action == "appeal-read":
            response = self.core("/appeals/" + resource)
            if response.status_code != 200:
                return {"error": response.json()["error_code"]}
            return response.json()
        source, version = data.get("source"), data.get("version")
        rejected = {"error": "STATE_CONFLICT", "rejected": True}
        if source == "transfer":
            if not isinstance(version, str):
                return rejected
        elif source != "incident" or type(version) is not int or version < 1:
            return rejected
        index = (source, resource, version)
        if index not in self.appeals:
            if source == "transfer":
                if not self.active or resource != self.active["id"]:
                    return rejected
                current = self.status()
                if (
                    current.json()["state"] != "DENIED"
                    or current.headers["ETag"] != version
                ):
                    return rejected
                reason = "DISPUTE_DENIAL"
            else:
                current = self.core("/incidents/" + resource)
                if current.status_code != 200:
                    return rejected
                incident = current.json()
                outcome = incident["version"] - int(incident["status"] == "CLOSED")
                if (
                    incident["status"] not in ("CLOSED", "OUTCOME_READY")
                    or outcome != version
                ):
                    return rejected
                reason = f"INCIDENT_OUTCOME_{outcome}"
            self.appeals[index] = dict(
                source=source, resource=resource, version=version, reason=reason
            )
        entry = self.appeals[index]
        reason = entry["reason"]
        payload = dict(resource_ref=resource, reason_code=reason)
        key = str(uuid5(UUID(resource), "appeal/" + reason))
        response = self.core("/appeals", (key, None, payload))
        result = response.json()
        if response.status_code != 201:
            if result["error_code"] in (
                "STATE_CONFLICT",
                "MALFORMED_REQUEST",
                "RESOURCE_NOT_FOUND",
                "VERSION_CONFLICT",
            ):
                if "id" not in entry:
                    del self.appeals[index]
                return rejected
            return {"error": result["error_code"]}
        entry["id"] = result["id"]
        return result

    def perform(self, action, data):
        if action == "url-scan":
            raw = data.get("url")
            try:
                return UrlScanner().scan(raw).as_dict()
            except UrlScanError:
                return {"error": "INVALID_URL"}
        if action in ("payee-verify", "payee-withdraw", "payee-status"):
            return payee(self, action, data)
        if action == "sync-transfer":
            if self.pending or not self.active or self.active["id"] != data.get("id"):
                return {"error": "VERSION_CONFLICT"}
            action = "refresh"
        if action in ("link", "link-status"):
            return link(self, action, data)
        if action == "deletions":
            cursor = data.get("cursor", "")
            if not isinstance(cursor, str) or (
                cursor
                and not re.fullmatch(
                    r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", cursor
                )
            ):
                return {"error": "MALFORMED_REQUEST"}
            response = self.core(
                "/internal/protect/deletions" + ("?cursor=" + cursor if cursor else "")
            )
            if response.status_code == 404:
                return {"error": "RESOURCE_NOT_FOUND"}
            response.raise_for_status()
            return response.json()
        if action in (
            "check-status",
            "check-submit",
            "check-cancel",
            "check-withdraw",
            "check-new",
        ):
            return check(self, action, data)
        if action in ("report-read", "report-submit"):
            return self.report(action, data)
        if action == "supplement":
            return self.supplement(data)
        if action in ("appeal-submit", "appeal-read"):
            return self.appeal(action, data)
        if action == "incident-submit":
            return self.submit_incident(data)
        if action == "incident-read":
            return self.read_incident(data)
        if action in ("notifications", "ack"):
            return self.notifications(data)
        if action == "open" and not self.active and not self.pending:
            accounts = self.core("/wallet/accounts")
            accounts.raise_for_status()
            account = accounts.json()["items"][0]
            return {"balance": account["balance_minor"], "recipients": RECIPIENTS}
        if action == "create" and not self.active and not self.pending:
            amount = data["amount"]
            recipient = data["recipient"]
            if (
                type(amount) is not int
                or not 0 < amount <= 9007199254740991
                or recipient not in RECIPIENTS
            ):
                return {"error": "INVALID_AMOUNT"}
            accounts = self.core("/wallet/accounts")
            accounts.raise_for_status()
            body = dict(
                payer_account_id=accounts.json()["items"][0]["account_id"],
                recipient_id=recipient,
                amount_minor=amount,
                currency="VND",
                client_reference=str(uuid4()),
            )
            self.pending = ("create", (str(uuid4()), None, body))
        if not self.active:
            if not self.pending or action not in ("create", "open", "refresh"):
                return {"error": "STATE_CONFLICT"}
            _, cmd = self.pending
            response = self.core("/transfers", cmd)
            result = response.json()
            if response.status_code == 201:
                target = result["transfer_id"]
            elif result.get("error_code") in (
                "RESOURCE_EXPIRED",
                "REEVALUATION_REQUIRED",
            ) and result.get("operation_ref"):
                target = result["operation_ref"]
            else:
                if (
                    response.status_code < 500
                    and result.get("error_code") != "OPERATION_IN_PROGRESS"
                    and response.status_code != 429
                ):
                    self.pending = None
                return {"error": result["error_code"]}
            body = cmd[2]
            self.active = dict(
                id=target,
                amount=body["amount_minor"],
                recipient=RECIPIENTS[body["recipient_id"]],
            )
            self.pending = None
            action = "refresh"
        current = self.status()
        state = current.json()
        if state["state"] in TERMINAL:
            self.pending = None
            if action == "new" and data.get("id") == self.active["id"]:
                if self.active.get("incidentPending") or self.active.get(
                    "incident"
                ) != data.get("incidentReceipt"):
                    return {
                        **self.active,
                        "version": current.headers["ETag"],
                        "transfer": state,
                    }
                self.active = self.completion = None
                return self.perform("open", {})
        resume = bool(
            self.pending
            and self.pending[0] == "reevaluate"
            and state["state"] == "EVALUATING"
        )
        if (
            self.pending
            and not resume
            and self.pending[1][1] != current.headers["ETag"]
        ):
            if self.pending[0] not in (
                "warning-acknowledgements",
                "step-up",
            ) or "CONFIRM" not in state.get("allowed_actions", []):
                self.pending = None
        if (
            self.pending
            and (resume or self.pending[0] in ("warning-acknowledgements", "step-up"))
            and action in ("refresh", "open")
        ):
            action = self.pending[0]
            data = {"id": self.active["id"], "version": current.headers["ETag"]}
        if action not in ("open", "refresh"):
            if (
                data.get("id") != self.active["id"]
                or data.get("version") != current.headers["ETag"]
            ):
                return {"error": "VERSION_CONFLICT"}
            allowed = {
                "confirm": "CONFIRM",
                "cancel": "CANCEL",
                "reevaluate": "RETRY",
                "warning-acknowledgements": "CONFIRM_WARNING",
                "step-up": "STEP_UP",
            }
            if self.pending and self.pending[0] == action:
                cmd = self.pending[1]
            else:
                if action not in allowed or allowed[action] not in state.get(
                    "allowed_actions", []
                ):
                    return {"error": "STATE_CONFLICT"}
                body = None
                if action not in ("cancel", "reevaluate"):
                    body = dict(
                        decision_id=state["decision_id"],
                        intent_version=state["intent_version"],
                        nonce=current.headers["X-Control-Nonce"],
                    )
                    if action == "warning-acknowledgements":
                        body["acknowledged"] = True
                    if action == "step-up":
                        body.update(
                            challenge_id=state["decision_id"],
                            response_ref=data["proof"],
                        )
                    if (
                        action == "confirm"
                        and self.completion
                        and self.completion[0] == state["decision_id"]
                    ):
                        body["completion_ids"] = [self.completion[1]]
                cmd = (str(uuid4()), current.headers["ETag"], body)
                self.pending = (action, cmd)
            response = self.core("/transfers/" + self.active["id"] + "/" + action, cmd)
            if response.status_code not in (200, 202):
                code = response.json()["error_code"]
                if response.status_code < 500 and code != "OPERATION_IN_PROGRESS":
                    self.pending = None
                if (
                    action == "confirm"
                    and response.status_code == 422
                    and code == "INSUFFICIENT_FUNDS_AFTER_REVIEW"
                ):
                    self.completion = None
                else:
                    return {"error": code}
            if action in ("warning-acknowledgements", "step-up"):
                result = response.json()
                self.completion = (result["decision_id"], result["completion_id"])
            self.pending = None
            current = self.status()
            state = current.json()
        if state["state"] == "HELD":
            self.active["wasHeld"] = True
        return {**self.active, "version": current.headers["ETag"], "transfer": state}


class Handler(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        pass

    def reply(self, status, data, media="application/json", cookie=False):
        payload = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.response_status = status
        self.response_outcome = (
            "error" if isinstance(data, dict) and data.get("error") else "ok"
        )
        self.send_response(status)
        self.send_header("Content-Type", media + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        if getattr(self, "trace_id", None):
            self.send_header("X-Request-ID", self.trace_id)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        if cookie:
            secure = "; Secure" if self.server.origin.startswith("https://") else ""
            self.send_header(
                "Set-Cookie",
                f"protect={self.server.cookie}; HttpOnly; SameSite=Strict; Path=/{secure}",
            )
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        self.trace_id = uuid4().hex
        started = time.perf_counter()
        try:
            return self._do_GET()
        finally:
            self.server.record_request(
                "GET",
                urlsplit(self.path).path,
                getattr(self, "response_status", 500),
                getattr(self, "response_outcome", "error"),
                time.perf_counter() - started,
            )

    def _do_GET(self):
        asset_path = urlsplit(self.path).path
        if asset_path == "/metrics":
            return self.reply(
                200,
                self.server.metrics_payload(),
                "text/plain; version=0.0.4",
            )
        if asset_path not in ASSETS:
            return self.reply(404, {})
        file, media = ASSETS[asset_path]
        self.reply(200, (ROOT / file).read_bytes(), media)

    def do_POST(self):
        self.trace_id = uuid4().hex
        started = time.perf_counter()
        try:
            return self._do_POST()
        finally:
            self.server.record_request(
                "POST",
                urlsplit(self.path).path,
                getattr(self, "response_status", 500),
                getattr(self, "response_outcome", "error"),
                time.perf_counter() - started,
            )

    def _do_POST(self):
        try:
            if self.path == "/wallet":
                if self.headers.get("Cookie") != "protect=" + self.server.cookie:
                    self.close_connection = True
                    return self.reply(403, {"error": "AUTHENTICATION_REQUIRED"})
                if (
                    self.headers.get("Origin") != self.server.origin
                    or self.headers.get("Content-Type") != "application/json"
                ):
                    self.close_connection = True
                    return self.reply(403, {})
            elif self.path == "/start":
                if (
                    self.headers.get("Origin") != self.server.origin
                    or self.headers.get("Content-Type") != "application/json"
                ):
                    self.close_connection = True
                    return self.reply(403, {})
            else:
                self.close_connection = True
                return self.reply(403, {})
            if (
                self.headers.get("Transfer-Encoding")
                or len(self.headers.get_all("Content-Length", [])) != 1
            ):
                self.close_connection = True
                return self.reply(400, {})
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self.close_connection = True
                return self.reply(400, {})
            if size > 2048 and self.path != "/wallet":
                self.close_connection = True
                return self.reply(403, {})
            if not 0 < size <= 13_384_000:
                return self.reply(400, {})
            if self.path == "/wallet" and not self.server.session_valid():
                self.close_connection = True
                return self.reply(403, {"error": "AUTHENTICATION_REQUIRED"})
            raw = self.rfile.read(size)
            data = json.loads(raw)
            if not isinstance(data, dict) or (
                size > 2048
                and not (
                    data.get("action") == "check-submit"
                    or (data.get("action") == "check-status" and size <= 50_000)
                    or (
                        size <= 13_334_000
                        and (
                            (
                                data.get("action") == "supplement"
                                and data.get("step") == "upload"
                            )
                            or (
                                data.get("action") == "report-submit"
                                and isinstance(data.get("content"), str)
                            )
                        )
                    )
                )
            ):
                return self.reply(400, {})
            with self.server.wallet.lock:
                if (
                    self.path == "/start"
                    and self.server.start
                    and data.get("code") == self.server.start
                ):
                    with self.server.session_lock:
                        self.server.start = None
                        self.server.cookie = secrets.token_urlsafe(32)
                        self.server.session_started_at = time.monotonic()
                        self.server.session_last_seen = self.server.session_started_at
                    return self.reply(200, {}, cookie=True)
                if (
                    self.path != "/wallet"
                    or self.headers.get("Cookie") != "protect=" + self.server.cookie
                ):
                    return self.reply(403, {"error": "AUTHENTICATION_REQUIRED"})
                try:
                    self.server.wallet.trace_id = self.trace_id
                    result = self.server.wallet.perform(data["action"], data)
                finally:
                    self.server.wallet.trace_id = None
                    self.server.wallet.checkpoint()
                if data["action"] == "open" and "error" not in result:
                    result["reportChoices"] = RECIPIENTS
                    result["reports"] = [
                        dict(
                            subject=k[0],
                            reason=k[1],
                            receipt=v.get("receipt"),
                            **({"attachment": True} if "digest" in v else {}),
                        )
                        for k, v in self.server.wallet.reports.items()
                    ]
                    result["appeals"] = [
                        {k: v for k, v in item.items() if k != "reason"}
                        for item in self.server.wallet.appeals.values()
                    ]
                if data["action"] == "deletions" and "error" in result:
                    return self.reply(
                        404 if result["error"] == "RESOURCE_NOT_FOUND" else 400, result
                    )
                return self.reply(200, result)
        except (
            requests.RequestException,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            sqlite3.Error,
        ):
            return self.reply(503, {"error": "OUTCOME_UNKNOWN"})


class Gateway(ThreadingHTTPServer):
    daemon_threads = False
    METRIC_ROUTES = frozenset((*ASSETS, "/metrics", "/wallet", "/start"))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.metrics_lock = threading.Lock()
        self.metrics = {}

    def record_request(self, method, route, status, outcome, duration):
        route = route if route in self.METRIC_ROUTES else "other"
        status_class = f"{status // 100}xx"
        key = (method, route, status_class, outcome)
        with self.metrics_lock:
            count, total = self.metrics.get(key, (0, 0.0))
            self.metrics[key] = (count + 1, total + duration)

    def metrics_payload(self):
        with self.metrics_lock:
            items = sorted(self.metrics.items())
        lines = [
            "# HELP protect_requests_total HTTP requests handled by the Protect gateway",
            "# TYPE protect_requests_total counter",
            "# HELP protect_request_duration_seconds Request duration in seconds",
            "# TYPE protect_request_duration_seconds summary",
        ]
        for (method, route, status, outcome), (count, total) in items:
            labels = (
                f'method="{method}",route="{route}",'
                f'status_class="{status}",outcome="{outcome}"'
            )
            lines.append(f"protect_requests_total{{{labels}}} {count}")
            lines.append(
                f"protect_request_duration_seconds_sum{{{labels}}} {total:.6f}"
            )
            lines.append(f"protect_request_duration_seconds_count{{{labels}}} {count}")
        return ("\n".join(lines) + "\n").encode()

    def session_valid(self, now=None):
        now = time.monotonic() if now is None else now
        with self.session_lock:
            started = self.session_started_at
            last_seen = self.session_last_seen
            if started is None or last_seen is None:
                return False
            if (
                now - last_seen >= self.session_idle_seconds
                or now - started >= self.session_absolute_seconds
            ):
                self.cookie = secrets.token_urlsafe(32)
                self.start = secrets.token_urlsafe(32)
                self.session_started_at = None
                self.session_last_seen = None
                return False
            self.session_last_seen = now
            return True

    def server_close(self):
        super().server_close()
        if hasattr(self, "wallet"):
            self.wallet.session.close()
            if self.wallet.recovery:
                self.wallet.recovery.db.close()


def gateway(
    url,
    token,
    *,
    verify=True,
    state_path=None,
    state_key=None,
    session_idle_seconds=None,
    session_absolute_seconds=None,
):
    if (state_path is None) != (state_key is None):
        raise ValueError("Configure both recovery path and key")
    wallet = Wallet(url, token, verify=verify)
    server = Gateway(("127.0.0.1", 0), Handler)
    server.wallet = wallet
    server.session_lock = threading.Lock()
    server.session_idle_seconds = parse_session_duration(
        session_idle_seconds
        if session_idle_seconds is not None
        else os.environ.get("PROTECT_SESSION_IDLE_SECONDS"),
        "PROTECT_SESSION_IDLE_SECONDS",
        900.0,
    )
    server.session_absolute_seconds = parse_session_duration(
        session_absolute_seconds
        if session_absolute_seconds is not None
        else os.environ.get("PROTECT_SESSION_ABSOLUTE_SECONDS"),
        "PROTECT_SESSION_ABSOLUTE_SECONDS",
        28_800.0,
    )
    if server.session_absolute_seconds < server.session_idle_seconds:
        server.server_close()
        raise ValueError("Absolute session lifetime must be at least the idle lifetime")
    server.session_started_at = None
    server.session_last_seen = None
    if state_path is not None:
        try:
            wallet.recovery = Recovery(state_path, state_key, wallet)
        except Exception:
            server.server_close()
            raise
    server.origin = f"http://127.0.0.1:{server.server_port}"
    server.cookie = secrets.token_urlsafe(32)
    server.start = secrets.token_urlsafe(32)
    return server


if __name__ == "__main__":
    with gateway(
        os.environ["PROTECT_CORE"],
        os.environ["PROTECT_TOKEN"],
        verify=parse_ca_setting(os.environ.get("PROTECT_CA")),
        state_path=os.environ["PROTECT_STATE_PATH"],
        state_key=base64.b64decode(os.environ["PROTECT_STATE_KEY"], validate=True),
    ) as app:
        print(app.origin + "/#" + app.start, flush=True)
        app.serve_forever()
