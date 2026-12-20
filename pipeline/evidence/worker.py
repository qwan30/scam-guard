"""Consent-fenced PostgreSQL image worker. Raw decoder output stays in memory."""

import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import subprocess
import time
from threading import Thread
import unicodedata
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb

from pipeline.evidence.context import extract

PHRASES = {
    ("mật", "khẩu"): "PASSWORD",
    ("chuyển", "khoản"): "TRANSFER",
    ("khẩn", "cấp"): "URGENCY",
    ("otp",): "OTP",
    ("urgent",): "URGENCY",
    ("password",): "PASSWORD",
    ("transfer",): "TRANSFER",
}
FIXTURES = {"fraud.invalid": "FLAGGED", "directory.invalid": "LISTED"}


def derive(raw, secret, tenant):
    if (
        len(secret) < 32
        or not isinstance(raw.get("words"), list)
        or not isinstance(raw.get("qr"), list)
    ):
        raise ValueError("decoder contract")
    words = raw["words"]
    if len(words) > 10000 or len(raw["qr"]) > 64:
        raise ValueError("decoder bounds")
    spans, entities, tokens = [], [], []

    def entity(source, value):
        if not isinstance(value, str) or len(value) > 4096:
            raise ValueError("entity")

        try:
            parsed = urlsplit(value)
            host = parsed.hostname if parsed.scheme in {"https", "http"} else None
        except ValueError:
            host = None
        digest = hmac.digest(
            secret, f"evidence-v1/{tenant}/{value}".encode(), "sha256"
        ).hex()
        entities.append(
            dict(source=source, reputation=FIXTURES.get(host, "UNKNOWN"), digest=digest)
        )

    for word in words:
        box, confidence, text = word["box"], word["confidence"], word["text"]
        if (
            not isinstance(box, list)
            or len(box) != 4
            or any(type(n) is not int or not 0 <= n <= 16000000 for n in box)
            or box[0] + box[2] > 16000000
            or box[1] + box[3] > 16000000
            or type(confidence) not in (float, int)
            or not 0 <= confidence <= 1
            or not isinstance(text, str)
        ):
            raise ValueError("word")
        tokens.append(unicodedata.normalize("NFC", text).casefold().strip(".,:;!?()"))
        code = None
        count = 1
        if tokens[-1].startswith(("https://", "http://")):
            code = "LINK"
            entity("LINK", text)
        elif tuple(tokens[-2:]) in PHRASES:
            count = min(2, len(tokens))
            code = PHRASES[tuple(tokens[-count:])]
        else:
            code = PHRASES.get((tokens[-1],))
        if code:
            group = words[len(tokens) - count : len(tokens)]
            boxes = [w["box"] for w in group]
            start = [min(b[i] for b in boxes) for i in (0, 1)]
            size = [max(b[i] + b[i + 2] for b in boxes) - start[i] for i in (0, 1)]
            spans.append(
                dict(
                    code=code,
                    box=start + size,
                    confidence=min(w["confidence"] for w in group),
                )
            )
    for value in raw["qr"]:
        entity("QR", value)
    overflow = len(spans) > 64 or len(entities) > 16
    if overflow:
        entities.sort(key=lambda e: (e["reputation"] != "FLAGGED", e["source"] != "QR"))
    confidence = min((s["confidence"] for s in spans), default=0)
    return dict(
        classifier_version="ocr-rules-v1",
        confidence=confidence,
        uncertain=overflow or confidence < 0.8,
        spans=spans[:64],
        entities=entities[:16],
        payment_fields=extract(words, raw["qr"], secret, tenant),
    )


def decode(data, image, media_type):
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
        raise ValueError("decoder image ID required")
    name = "sg-decode-" + uuid4().hex
    args = [
        "docker",
        "run",
        "--pull=never",
        "--rm",
        "--name",
        name,
        "-i",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=32",
        "--memory=512m",
        "--memory-swap=512m",
        "--cpus=1",
        "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=64m",
        "--log-driver=none",
        image,
        media_type,
    ]
    return run_decoder(args, data, name)


def run_decoder(args, data, name):
    output = bytearray()
    with subprocess.Popen(
        args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    ) as process:

        def receive():
            output.extend(process.stdout.read(262146))
            if len(output) > 262145:
                process.kill()

        def send():
            try:
                with process.stdin:
                    process.stdin.write(data)
            except BrokenPipeError:
                pass

        reader = Thread(target=receive)
        writer = Thread(target=send)
        reader.start()
        writer.start()
        try:
            process.wait(timeout=35)
        except subprocess.TimeoutExpired:
            process.kill()
            raise
        finally:
            if process.poll() != 0:
                subprocess.run(
                    ["docker", "rm", "-f", name], capture_output=True, timeout=5
                )
            reader.join()
            writer.join()
    if process.returncode or len(output) > 262145:
        raise ValueError("decoder failed or exceeded output limit")
    result = json.loads(output)
    if not isinstance(result, dict):
        raise ValueError("decoder contract")
    return result


class Worker:
    def __init__(self, conn, tenant, root, secret, image):
        self.conn = conn
        self.tenant = str(UUID(str(tenant)))
        self.root = Path(root).resolve(strict=True)
        self.secret = secret
        self.image = image
        if not conn.autocommit or len(secret) < 32:
            raise ValueError("worker configuration")

    def query(self, statement, args=()):
        with self.conn.transaction():
            self.conn.execute("SET LOCAL statement_timeout='8s'")
            self.conn.execute(
                "SELECT set_config('app.tenant_id',%s,true)", (self.tenant,)
            )
            return self.conn.execute(statement, args).fetchall()

    def job(self, eid, op, token=None, detail=None):
        return self.query(
            "SELECT evidence_job(%s,%s,%s,%s)",
            (eid, op, token, Jsonb(detail) if detail else None),
        )[0][0]

    def process(self, eid):
        item = self.job(eid, "claim")
        if "token" not in item:
            return item["status"]
        token = item["token"]
        try:
            key = item["object_key"]
            generation = str(UUID(key.split("/")[-1]))
            prefix = f"{self.tenant}/EVIDENCE_CHECK/{UUID(str(eid))}/1/"
            path = self.root / key
            if key != prefix + generation or path.resolve(strict=True) != path:
                return self.job(eid, "reject", token)["status"]
            with path.open("rb") as f:
                data = f.read(10_000_001)
            if (
                len(data) != item["size_bytes"]
                or hashlib.sha256(data).hexdigest() != item["sha256"]
            ):
                return self.job(eid, "reject", token)["status"]
            output = decode(data, self.image, item["media_type"])
            if output["status"] == "REJECTED":
                return self.job(eid, "reject", token)["status"]
            if output["status"] != "CLEAN":
                return self.job(eid, "fail", token)["status"]
            status = self.job(eid, "scan_clean", token)["status"]
            if status != "PROCESSING":
                return status
            detail = derive(output, self.secret, self.tenant)
        except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
            return self.job(eid, "fail", token)["status"]
        return self.job(eid, "ready", token, detail)["status"]

    def drain(self):
        states = []
        for row in self.query("SELECT * FROM evidence_pending() LIMIT 32"):
            try:
                states.append(self.process(row[0]))
            except (
                psycopg.errors.QueryCanceled,
                psycopg.errors.LockNotAvailable,
                psycopg.errors.DeadlockDetected,
            ):
                states.append("RETRY")
        return states


def serve():
    delay = 1
    while True:
        try:
            with psycopg.connect(
                os.environ["EVIDENCE_DSN"], autocommit=True, connect_timeout=5
            ) as connection:
                worker = Worker(
                    connection,
                    os.environ["EVIDENCE_TENANT"],
                    os.environ["WALLET_OBJECT_ROOT"],
                    base64.b64decode(os.environ["EVIDENCE_ENTITY_KEY"], validate=True),
                    os.environ["EVIDENCE_DECODER_ID"],
                )
                while True:
                    states = worker.drain()
                    delay = 1
                    if "RETRY" in states:
                        print("evidence job lock timeout, retry pending", flush=True)
                    time.sleep(2 if states else 5)
        except (psycopg.OperationalError, psycopg.InterfaceError):
            print("evidence database unavailable, reconnecting", flush=True)
            time.sleep(delay)
            delay = min(delay * 2, 30)


if __name__ == "__main__":
    serve()
