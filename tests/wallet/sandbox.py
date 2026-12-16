"""Ephemeral PostgreSQL and loopback-only Java wallet for WP02 checks."""

import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
import uuid
from contextlib import contextmanager

import requests
from testcontainers.core.config import testcontainers_config
from testcontainers.core.container import DockerContainer

HERE = Path(__file__).resolve().parent
DB = HERE.parent / "db"
CORE = Path("services/core")
IMAGE = (
    "postgres@sha256:4e6e670bb069649261c9c18031f0aded7bb249a5b6664ddec29c013a89310d50"
)
T = "00000000-0000-4000-8000-000000000001"
U = "10000000-0000-4000-8000-000000000001"
PAYER = "20000000-0000-4000-8000-000000000001"


def uid():
    return str(uuid.uuid4())


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class Sandbox:
    def __init__(self, pg, env):
        self.pg = pg
        self.env = env
        self.process = None

    def sql(self, statement):
        result = self.pg.exec_run(
            [
                "psql",
                "-XAtq",
                "-U",
                "postgres",
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                statement,
            ]
        )
        assert not result.exit_code, result.output
        return result.output.decode().strip()

    def token(self, tenant=T, user=U, ttl=3600):
        claims = dict(
            iss="https://sandbox.sentinel.invalid",
            aud="sentinel-wallet",
            sub=user,
            sid=user,
            tenant_id=tenant,
            exp=int(time.time()) + ttl,
        )
        data = (
            b64(b'{"alg":"HS256","typ":"JWT"}') + "." + b64(json.dumps(claims).encode())
        )
        key = base64.b64decode(self.env["WALLET_JWT_KEY"])
        return data + "." + b64(hmac.digest(key, data.encode(), hashlib.sha256))

    def start(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}/api/v1"
        with open("wallet-server.log", "ab") as stream:
            self.process = subprocess.Popen(
                [
                    "java",
                    "-jar",
                    CORE / "target/wallet-1.0.0.jar",
                    f"--server.port={port}",
                ],
                env=self.env,
                stdout=stream,
                stderr=subprocess.STDOUT,
            )
        for _ in range(480):
            if self.process.poll() is not None:
                break
            try:
                if requests.get(self.url + "/me", timeout=3).status_code == 401:
                    return
            except requests.ConnectionError:
                pass
            time.sleep(0.25)
        raise RuntimeError("Wallet failed to start, see wallet-server.log")

    def stop(self):
        if self.process is not None:
            self.process.kill()
            self.process.wait(timeout=30)
            self.process = None

    def call(self, path, data=None, *, key=None, tag=None, token=None, method=None):
        headers = {
            "X-Request-ID": uid(),
            "Authorization": "Bearer " + (token or self.token()),
        }
        if key:
            headers["Idempotency-Key"] = key
        if tag:
            headers["If-Match"] = tag
        return requests.request(
            method or ("POST" if key else "GET"),
            self.url + path,
            json=data,
            headers=headers,
            timeout=25,
        )


@contextmanager
def sandbox():
    password = secrets.token_urlsafe(32)
    testcontainers_config.ryuk_disabled = True
    pg = DockerContainer(IMAGE).with_env("POSTGRES_PASSWORD", password)
    pg.with_bind_ports(5432, ("127.0.0.1", None))
    with pg:
        instance = pg.get_wrapped_container()
        instance.reload()
        port = instance.ports["5432/tcp"][0]["HostPort"]
        for _ in range(90):
            if (
                instance.exec_run(
                    ["pg_isready", "-q", "-h", "127.0.0.1", "-U", "postgres"]
                ).exit_code
                == 0
            ):
                break
            time.sleep(0.5)
        migrations = CORE / "src/main/resources/db/migration"
        subprocess.run(
            [
                "java",
                "-cp",
                DB / "target/dependency/*",
                DB / "Migrate.java",
                port,
                "postgres",
                migrations.resolve().as_posix(),
                str(len(list(migrations.glob("V*__*.sql")))),
            ],
            env=os.environ | {"SANDBOX_PG": password},
            check=True,
        )
        secret = secrets.token_urlsafe(32)
        seed = (
            b"\\set app_password "
            + secret.encode()
            + b"\n"
            + (HERE / "seed.sql").read_bytes()
        )
        subprocess.run(
            [
                "docker",
                "exec",
                "-i",
                instance.id,
                "psql",
                "-Xq",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                "postgres",
            ],
            input=seed,
            check=True,
        )
        env = os.environ | dict(
            WALLET_DATABASE_URL=f"jdbc:postgresql://127.0.0.1:{port}/postgres",
            WALLET_DATABASE_USER="sandbox_api",
            WALLET_DATABASE_PASSWORD=secret,
            WALLET_JWT_KEY=base64.b64encode(secrets.token_bytes(32)).decode(),
            WALLET_HMAC_KEY=base64.b64encode(secrets.token_bytes(32)).decode(),
        )
        wallet = Sandbox(instance, env)
        try:
            wallet.start()
            yield wallet
        finally:
            wallet.stop()
