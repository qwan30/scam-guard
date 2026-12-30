"""Exercise Flyway SQL on disposable PostgreSQL, including a pre-upgrade fixture."""

from pathlib import Path
import json
from datetime import datetime
from jsonschema import Draft202012Validator, FormatChecker
import subprocess
import time
import os
import shutil
import secrets
import docker
from testcontainers.core.container import DockerContainer
from testcontainers.core.config import testcontainers_config

HERE = Path(__file__).resolve().parent
MIGRATIONS = HERE.parents[1] / "services/core/src/main/resources/db/migration"
IMAGE = (
    "postgres@sha256:4e6e670bb069649261c9c18031f0aded7bb249a5b6664ddec29c013a89310d50"
)


def require_docker():
    client = None
    try:
        client = docker.from_env(timeout=5)
        client.ping()
    except docker.errors.DockerException:
        raise RuntimeError(
            "Docker Linux engine unavailable; start Docker Desktop before database integration"
        ) from None
    finally:
        if client is not None:
            client.close()


def check_events(container, db):
    result = subprocess.check_output(
        [
            "docker",
            "exec",
            container,
            "psql",
            "-U",
            "postgres",
            "-At",
            "-d",
            db,
            "-c",
            "SELECT row_to_json(o) FROM outbox o ORDER BY aggregate_version",
        ]
    )
    assert len(result.splitlines()) == 6
    for line in result.splitlines():
        row = json.loads(line)
        schema = json.loads(
            Path(f"contracts/events/{row['event_type']}.schema.json").read_bytes()
        )
        event = {k: row[k] for k in schema["required"]}
        for key in ("occurred_at", "available_at"):
            event[key] = (
                datetime.fromisoformat(row[key]).isoformat().replace("+00:00", "Z")
            )
        Draft202012Validator(schema, format_checker=FormatChecker()).validate(event)
        assert json.loads(row["partition_key"]) == [
            event["tenant_id"],
            event["aggregate_id"],
        ]


def exercise(container, port, password):
    def migrate(db, target):
        subprocess.run(
            [
                "java",
                "-cp",
                HERE / "target/dependency/*",
                HERE / "Migrate.java",
                port,
                db,
                MIGRATIONS.resolve().as_posix(),
                str(target),
            ],
            env=os.environ | {"SANDBOX_PG": password},
            check=True,
        )

    def execute(*args, data=None):
        subprocess.run(
            ["docker", "exec", "-i", container, *args], input=data, check=True
        )

    def sql(db, path):
        execute(
            "psql",
            "-Xq",
            "-U",
            "postgres",
            "-d",
            db,
            "-v",
            "ON_ERROR_STOP=1",
            "-f",
            "-",
            data=path.read_bytes(),
        )

    for _ in range(60):
        result = subprocess.run(
            [
                "docker",
                "exec",
                container,
                "pg_isready",
                "-q",
                "-U",
                "postgres",
                "-h",
                "127.0.0.1",
            ]
        )
        if result.returncode == 0:
            break
        time.sleep(0.5)
    else:
        raise RuntimeError("PostgreSQL startup failed")

    migrations = sorted(
        MIGRATIONS.glob("V*__*.sql"), key=lambda p: int(p.name[1:].split("__")[0])
    )
    for db in ("clean", "upgrade", "restored"):
        execute("createdb", "-U", "postgres", db)
    for db in ("clean", "upgrade"):
        if db == "upgrade":
            migrate(db, 1)
            sql(db, HERE / "seed.sql")
        migrate(db, len(migrations))
        if db == "clean":
            sql(db, HERE / "seed.sql")
        sql(db, HERE / "checks.sql")
        check_events(container, db)
        sql(db, HERE / "fences.sql")
        sql(db, HERE / "investigation.sql")
        sql(db, HERE / "associations.sql")
        sql(db, HERE / "wallet.sql")
        vectors = HERE.parent / "decision/vectors.sql"
        sql(db, vectors)
    snapshot = "scamguard-snapshot-" + secrets.token_hex(8)
    execute("pg_dump", "-U", "postgres", "-Fc", "-f", snapshot, "upgrade")
    execute("pg_restore", "-U", "postgres", "-e", "-d", "restored", snapshot)
    sql("restored", HERE / "restore.sql")
    print("PASS PostgreSQL clean, upgrade and restore")


def main():
    try:
        require_docker()
    except RuntimeError as failure:
        print(f"FAIL {failure}")
        raise SystemExit(1) from None
    subprocess.run(
        [
            shutil.which("mvn"),
            "-B",
            "-q",
            "org.apache.maven.plugins:maven-clean-plugin:3.4.1:clean",
            "org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy-dependencies",
        ],
        cwd=HERE,
        check=True,
    )
    password = secrets.token_urlsafe(32)
    testcontainers_config.ryuk_disabled = True
    pg = DockerContainer(IMAGE).with_env("POSTGRES_PASSWORD", password)
    pg.with_bind_ports(5432, ("127.0.0.1", None))
    with pg:
        instance = pg.get_wrapped_container()
        instance.reload()
        port = instance.ports["5432/tcp"][0]["HostPort"]
        exercise(instance.id, port, password)


if __name__ == "__main__":
    main()
