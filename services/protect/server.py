"""Single-user loopback gateway for the disposable sandbox wallet."""

import json
import os
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import UUID, uuid4, uuid5

import requests

ROOT = Path(__file__).parent
ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}
NAMES = ["An", "Bình", "Chi", "Dũng", "Giang", "Hà", "Lan", "Minh"]
RECIPIENTS = {
    f"40000000-0000-4000-8000-{n:012d}": f"{name} · •••• {n:04d}"
    for n, name in enumerate(NAMES, 1)
}
TERMINAL = {"POSTED", "CANCELLED", "EXPIRED", "DENIED"}


class Wallet:
    def __init__(self, url, token):
        if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}/api/v1", url):
            raise ValueError("Loopback Core required")
        self.url = url
        self.token = token
        self.lock = threading.Lock()
        self.appeals = {}
        self.session = requests.Session()
        self.session.trust_env = False
        self.active = None
        self.pending = None
        self.completion = None

    def core(self, path, command=None):
        headers = {
            "Authorization": "Bearer " + self.token,
            "X-Request-ID": str(uuid4()),
        }
        body = None
        if command:
            key, tag, body = command
            headers["Idempotency-Key"] = key
            if tag:
                headers["If-Match"] = tag
        return self.session.request(
            "POST" if command else "GET",
            self.url + path,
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
    def log_message(self, *args):
        pass

    def reply(self, status, data, media="application/json", cookie=False):
        payload = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", media + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        if cookie:
            self.send_header(
                "Set-Cookie",
                f"protect={self.server.cookie}; HttpOnly; SameSite=Strict; Path=/",
            )
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.path not in ASSETS:
            return self.reply(404, {})
        file, media = ASSETS[self.path]
        self.reply(200, (ROOT / file).read_bytes(), media)

    def do_POST(self):
        self.connection.settimeout(5)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 2048:
                return self.reply(400, {})
            raw = self.rfile.read(size)
            if (
                self.headers.get("Origin") != self.server.origin
                or self.headers.get("Content-Type") != "application/json"
            ):
                return self.reply(403, {})
            data = json.loads(raw)
            if not isinstance(data, dict):
                return self.reply(400, {})
            with self.server.wallet.lock:
                if (
                    self.path == "/start"
                    and self.server.start
                    and data.get("code") == self.server.start
                ):
                    self.server.start = None
                    return self.reply(200, {}, cookie=True)
                if (
                    self.path != "/wallet"
                    or self.headers.get("Cookie") != "protect=" + self.server.cookie
                ):
                    return self.reply(403, {"error": "AUTHENTICATION_REQUIRED"})
                result = self.server.wallet.perform(data["action"], data)
                if data["action"] == "open" and "error" not in result:
                    result["appeals"] = [
                        {k: v for k, v in item.items() if k != "reason"}
                        for item in self.server.wallet.appeals.values()
                    ]
                return self.reply(200, result)
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
            return self.reply(503, {"error": "OUTCOME_UNKNOWN"})


def gateway(url, token):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.wallet = Wallet(url, token)
    server.origin = f"http://127.0.0.1:{server.server_port}"
    server.cookie = secrets.token_urlsafe(32)
    server.start = secrets.token_urlsafe(32)
    return server


if __name__ == "__main__":
    with gateway(os.environ["PROTECT_CORE"], os.environ["PROTECT_TOKEN"]) as app:
        print(app.origin + "/#" + app.start, flush=True)
        app.serve_forever()
