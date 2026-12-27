"""Standalone Windows PostgreSQL fallback for the Chrome recovery scenario."""

import base64
import os
import secrets
import socket
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import psycopg
from playwright.sync_api import sync_playwright
from psycopg import sql

from run_protect_restart import verify
from sandbox import CORE, HERE, Sandbox, migrate, configure_tls


class NativeWallet(Sandbox):
    def sql(self, statement):
        def field(value):
            if isinstance(value, bool):
                return "t" if value else "f"
            return "" if value is None else str(value)

        with self.pg.cursor() as cursor:
            cursor.execute(statement)
            if not cursor.description:
                return ""
            return "\n".join("|".join(map(field, row)) for row in cursor)


def run(folder, exercise=None):
    binaries = Path(os.environ["PG_BIN"]).resolve(strict=True)
    cluster = folder / "cluster"
    password = secrets.token_urlsafe(32)
    secret = secrets.token_urlsafe(32)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
    pwfile = folder / "init.secret"
    pwfile.write_text(password, encoding="ascii")
    try:
        subprocess.run(
            [
                binaries / "initdb.exe",
                "-D",
                cluster,
                "-U",
                "postgres",
                "--auth=scram-sha-256",
                "--no-locale",
                "-E",
                "UTF8",
                f"--pwfile={pwfile}",
            ],
            check=True,
        )
    finally:
        pwfile.unlink()
    control = [binaries / "pg_ctl.exe", "-D", cluster, "-w"]
    subprocess.run(
        control
        + [
            "-l",
            folder / "postgres.log",
            "-o",
            f"-h 127.0.0.1 -p {port} -c timezone=UTC",
            "start",
        ],
        check=True,
    )
    try:
        with psycopg.connect(
            host="127.0.0.1",
            port=port,
            user="postgres",
            password=password,
            dbname="postgres",
            autocommit=True,
        ) as pg:
            version = pg.execute("show server_version_num").fetchone()[0]
            assert version == "160013", version
            psycopg.types.json.set_json_loads(
                lambda raw: bytes(raw).decode("utf-8"), context=pg
            )
            migrate(CORE, port, password)
            seed = (HERE / "seed.sql").read_text(encoding="utf8")
            pg.execute(
                sql.SQL(seed.replace(":'app_password'", "{}")).format(
                    sql.Literal(secret)
                )
            )
            env = os.environ | dict(
                WALLET_DATABASE_URL=f"jdbc:postgresql://127.0.0.1:{port}/postgres",
                WALLET_DATABASE_USER="sandbox_api",
                WALLET_DATABASE_PASSWORD=secret,
                WALLET_JWT_KEY=base64.b64encode(secrets.token_bytes(32)).decode(),
                WALLET_HMAC_KEY=base64.b64encode(secrets.token_bytes(32)).decode(),
            )
            wallet = NativeWallet(pg, env)
            assert (
                wallet.sql("SELECT true, false, NULL, 1, 0, 'True'") == "t|f||1|0|True"
            )
            if exercise:
                wallet.verify = configure_tls(env, folder)
            try:
                wallet.start()
                if exercise:
                    return exercise(wallet)
                with (
                    sync_playwright() as pw,
                    pw.chromium.launch(channel="chrome", headless=True) as browser,
                ):
                    verify(wallet, browser, folder / "protect.state")
            finally:
                wallet.stop()
    finally:
        subprocess.run(control + ["-m", "fast", "stop"], check=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    with TemporaryDirectory() as root:
        run(Path(root))
