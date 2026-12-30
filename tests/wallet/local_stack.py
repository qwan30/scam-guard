"""Run the persistent synthetic lite stack from the repository root."""

import argparse
from contextlib import closing, contextmanager, ExitStack
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
import secrets
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

import psycopg
import requests
from psycopg import sql

from local_bootstrap import (
    STATE,
    check,
    check_profile,
    dependencies,
    local_docker,
    postgres_image,
    read_keys,
    secure,
    wallet_environment,
)
from sandbox import CORE, HERE, IMAGE, Sandbox, T, U, configure_tls, migrate
from demo_protect import CheckWorker, Purger, Worker, decoder_id, directory
from pipeline.evidence.purge import Archive, check_store

ROLES = ("check", "evidence", "purge")
NAME = "scamguard-lite-" + STATE.name
JAR = CORE / "target/wallet-1.0.0.jar"


@contextmanager
def exclusive(name):
    path = STATE / name
    with path.open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def save(name, value):
    with TemporaryDirectory(dir=STATE) as temp:
        file = Path(temp) / name
        with file.open("x", encoding="ascii") as stream:
            os.chmod(file, 0o600)
            json.dump(value, stream)
        file.replace(STATE / name)


def read(name):
    path = STATE / name
    secure(path)
    return json.loads(path.read_bytes())


def database(client, *, create=False):
    identity = STATE / "postgres.json"
    if not identity.exists():
        check(
            create
            and not identity.is_symlink()
            and not (STATE / "initialized.json").exists()
            and not (STATE / "objects").exists()
            and not (STATE / "journal").exists(),
            "local database identity missing",
        )
        postgres_image(client)
        file = "/run/secrets/local-postgres"
        pg = client.containers.create(
            IMAGE,
            name=NAME,
            labels={"scamguard.lite": STATE.name},
            ports={"5432/tcp": ("127.0.0.1", None)},
            environment={"POSTGRES_PASSWORD_FILE": file},
            volumes={str(STATE / "keys/postgres"): {"bind": file, "mode": "ro"}},
        )
        save("postgres.json", pg.id)
    cid = read("postgres.json")
    pg = client.containers.get(cid)
    check(
        pg.id == cid
        and pg.name == NAME
        and pg.labels.get("scamguard.lite") == STATE.name
        and pg.attrs["Config"]["Image"] == IMAGE,
        "foreign database",
    )
    return pg


def loopback(pg):
    pg.reload()
    endpoints = pg.ports["5432/tcp"]
    check(
        len(endpoints) == 1 and endpoints[0]["HostIp"] == "127.0.0.1",
        "database binding",
    )
    return str(int(endpoints[0]["HostPort"]))


def connect(port, keys, role="postgres"):
    user = role if role == "postgres" else f"sg_{role}_{T}"
    return psycopg.connect(
        host="127.0.0.1",
        hostaddr="127.0.0.1",
        port=port,
        user=user,
        password=keys[role],
        dbname="postgres",
        connect_timeout=5,
        autocommit=True,
    )


def prepare(pg, keys):
    if pg.status in {"created", "exited"}:
        pg.start()
    port = loopback(pg)
    for _ in range(90):
        try:
            with connect(port, keys) as db:
                check(db.info.server_version == 160013, "PostgreSQL version")
            break
        except psycopg.OperationalError:
            time.sleep(0.5)
    else:
        raise RuntimeError("PostgreSQL unavailable")
    migrate(CORE, port, keys["postgres"])
    with connect(port, keys) as db, db.transaction():
        for role in ROLES:
            user = f"sg_{role}_{T}"
            if not db.execute(
                "SELECT 1 FROM pg_roles WHERE rolname=%s", (user,)
            ).fetchone():
                db.execute(
                    sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} IN ROLE {}").format(
                        sql.Identifier(user),
                        sql.Literal(keys[role]),
                        sql.Identifier("sentinel_" + role),
                    )
                )
    return port


class DirectoryWriter:
    def __init__(self, db):
        self.db = db

    def sql(self, statement):
        self.db.execute(statement)


def seed(port, keys):
    with connect(port, keys) as db, db.transaction():
        present = db.execute("SELECT EXISTS(SELECT 1 FROM tenants)").fetchone()[0]
        if not present:
            script = (HERE / "seed.sql").read_text(encoding="utf8")
            db.execute(
                sql.SQL(script.replace(":'app_password'", "{}")).format(
                    sql.Literal(keys["wallet"])
                )
            )
            directory(DirectoryWriter(db), bytes.fromhex(keys["directory"]))
        check(
            db.execute(
                "SELECT count(*) FROM payee_directory WHERE tenant_id=%s", (T,)
            ).fetchone()
            == (8,),
            "incomplete fixture",
        )
        check(
            db.execute(
                "SELECT 1 FROM wallet_sessions WHERE tenant_id=%s AND id=%s AND user_id=%s AND revoked_at IS NULL AND expires_at>now()",
                (T, U, U),
            ).fetchone(),
            "session expired or revoked",
        )
        return "preserved" if present else "created"


def stores(keys, create):
    objects = STATE / "objects"
    journal = STATE / "journal"
    if create:
        objects.mkdir(mode=0o700, exist_ok=True)
        journal.mkdir(mode=0o700, exist_ok=True)
    secure(objects, directory=True)
    secure(journal, directory=True)
    archive = Archive(journal, T, bytes.fromhex(keys["journal"]))
    if create and not (objects / T).exists():
        (objects / T).mkdir(mode=0o700)
        with (objects / T / ".store-id").open("x", encoding="ascii") as stream:
            stream.write(T)
        archive.provision()
    check_store(objects, T)
    archive.mounted()
    return objects, journal


def fingerprint():
    with JAR.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def serve(port, nonce, keys):
    with (
        exclusive("service.lock"),
        TemporaryDirectory(dir=STATE) as temp,
        ExitStack() as stack,
    ):
        digest = fingerprint()
        objects, journal = stores(keys, False)
        env = {
            k: v
            for k, v in os.environ.items()
            if k.upper()
            in {
                "PATH",
                "SYSTEMROOT",
                "WINDIR",
                "TEMP",
                "TMP",
                "JAVA_HOME",
                "HOME",
                "USERPROFILE",
                "LANG",
            }
        }
        env.update(
            wallet_environment(keys),
            WALLET_DATABASE_URL=f"jdbc:postgresql://127.0.0.1:{port}/postgres",
        )
        wallet = Sandbox(None, env)
        wallet.verify = configure_tls(env, Path(temp))
        env["WALLET_OBJECT_ROOT"] = str(objects)
        checks, images, deletion = [
            stack.enter_context(connect(port, keys, r)) for r in ROLES
        ]
        jobs = CheckWorker(checks, T)
        reader = Worker(
            images, T, objects, bytes.fromhex(keys["directory"]), decoder_id()
        )
        purger = Purger(deletion, T, objects, journal, bytes.fromhex(keys["journal"]))
        stack.callback(wallet.stop)
        wallet.start()
        while read("request.json") == nonce:
            check(wallet.process.poll() is None, "Core stopped")
            ready = (STATE / "seeded.json").exists() and read("seeded.json") == nonce
            if ready:
                jobs.expire()
                jobs.step()
                reader.drain()
                purger.drain()
            save(
                "status.json",
                dict(
                    nonce=nonce,
                    workers_ready=ready,
                    api_port=urlsplit(wallet.url).port,
                    at=time.time(),
                    url=wallet.url,
                    cert=wallet.verify,
                    jar=digest,
                    port=port,
                ),
            )
            time.sleep(0.5)


def live(nonce, port):
    record = read("status.json")
    check(
        nonce
        and record["nonce"] == nonce
        and 0 <= time.time() - record["at"] < 30
        and record["port"] == port
        and record["jar"] == fingerprint(),
        "service not current",
    )
    parsed = urlsplit(record["url"])
    check(
        parsed.scheme == "https"
        and parsed.hostname == "127.0.0.1"
        and parsed.port is not None
        and parsed.port == record.get("api_port")
        and 1 <= parsed.port <= 65535
        and parsed.path == "/api/v1"
        and not parsed.query
        and not parsed.fragment
        and not parsed.username
        and not parsed.password,
        "unsafe service URL",
    )
    cert = Path(record["cert"]).resolve()
    root = STATE.resolve()
    check(cert.is_relative_to(root), "certificate outside state")
    secure(cert)
    check(cert.suffix == ".pem", "unexpected certificate")
    session = requests.Session()
    session.trust_env = False
    response = session.get(
        record["url"] + "/me",
        verify=str(cert),
        timeout=5,
        allow_redirects=False,
        proxies={"http": None, "https": None},
    )
    check(response.status_code == 401, "Core not ready")
    record["cert"] = str(cert)
    return record


def up(pg, keys):
    with exclusive("service.lock"):
        mvn = shutil.which("mvn")
        for project, goals in (
            (
                "tests/db",
                [
                    "org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy-dependencies"
                ],
            ),
            ("services/core", ["clean", "package"]),
        ):
            subprocess.run(
                [mvn, "-B", "-ntp", "-f", project + "/pom.xml", *goals],
                check=True,
                timeout=600,
            )
        stores(keys, not (STATE / "initialized.json").exists())
        save("initialized.json", True)
        port = prepare(pg, keys)
        nonce = secrets.token_hex(16)
        with connect(port, keys) as db:
            if db.execute("SELECT EXISTS(SELECT 1 FROM tenants)").fetchone()[0]:
                save("seeded.json", nonce)
        save("request.json", nonce)
    options = (
        {
            "creationflags": subprocess.CREATE_NO_WINDOW
            | subprocess.CREATE_NEW_PROCESS_GROUP
        }
        if os.name == "nt"
        else {"start_new_session": True}
    )
    proc = subprocess.Popen(
        [sys.executable, "-X", "utf8", __file__, "serve", port, nonce],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **options,
    )
    try:
        for _ in range(300):
            check(proc.poll() is None, "local supervisor failed")
            try:
                return live(nonce, port)
            except (OSError, ValueError):
                time.sleep(0.5)
        raise TimeoutError("local supervisor startup")
    except BaseException:
        save("request.json", None)
        raise


def down(pg):
    save("request.json", None)
    for _ in range(120):
        try:
            with exclusive("service.lock"):
                break
        except OSError:
            time.sleep(0.5)
    else:
        raise TimeoutError("supervisor shutdown")
    if pg.status == "running":
        pg.stop(timeout=30)
    pg.reload()
    check(pg.status in {"created", "exited"}, "database still running")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("up", "migrate", "seed", "down", "serve"))
    parser.add_argument("port", nargs="?")
    parser.add_argument("nonce", nargs="?")
    args = parser.parse_args()
    if args.action == "down":
        secure(STATE.parent, directory=True)
        secure(STATE, directory=True)
    else:
        check_profile()
        keys = read_keys(STATE)
    if args.action == "serve":
        check(args.nonce and args.nonce == read("request.json"), "startup cancelled")
        with closing(local_docker()) as client:
            check(loopback(database(client)) == args.port, "wrong database")
        serve(args.port, args.nonce, keys)
        return
    if args.action == "up":
        dependencies()
    with exclusive("command.lock"), closing(local_docker()) as client:
        pg = database(client, create=args.action == "up")
        if args.action == "down":
            down(pg)
            print("PASS stopped lite services with storage retained")
        elif args.action == "up":
            record = up(pg, keys)
            print(
                "PASS lite Core with embedded RiskSandbox",
                "workers ready" if record["workers_ready"] else "workers awaiting seed",
                record["url"],
            )
        else:
            port = loopback(pg)
            if args.action == "migrate":
                migrate(CORE, port, keys["postgres"])
            else:
                nonce = read("request.json")
                live(nonce, port)
                result = seed(port, keys)
                save("seeded.json", nonce)
                for _ in range(60):
                    record = live(nonce, port)
                    if record["workers_ready"]:
                        break
                    time.sleep(0.5)
                else:
                    raise TimeoutError("workers not ready")
                wallet = Sandbox(None, wallet_environment(keys))
                wallet.url, wallet.verify = record["url"], record["cert"]
                check(
                    wallet.call("/me").status_code == 200, "wallet session unavailable"
                )
                print("PASS lite seed", result, "authenticated Core and workers ready")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        reason = type(error).__name__
        if type(error) is ValueError:
            reason = str(error)
        elif isinstance(error, FileNotFoundError):
            reason = "missing state or build, run bootstrap and up"
        raise SystemExit("Lite command failed: " + reason) from None
