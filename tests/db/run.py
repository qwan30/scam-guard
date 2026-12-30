"""Exercise Flyway SQL on disposable PostgreSQL, including a pre-upgrade fixture."""
from pathlib import Path
import subprocess
import time

HERE = Path(__file__).resolve().parent
MIGRATIONS = HERE.parents[1] / "services/core/src/main/resources/db/migration"
IMAGE = "postgres:16.13-alpine"


def exercise(container):
    def execute(*args, data=None):
        subprocess.run(["docker", "exec", "-i", container, *args], input=data, check=True)

    def sql(db, path, transaction=False):
        flags = ["-1"] if transaction else []
        execute("psql", "-Xq", "-U", "postgres", "-d", db, "-v", "ON_ERROR_STOP=1",
                *flags, "-f", "-", data=path.read_bytes())

    for _ in range(60):
        result = subprocess.run(["docker", "exec", container, "pg_isready", "-q",
                                 "-U", "postgres", "-h", "127.0.0.1"])
        if result.returncode == 0:
            break
        time.sleep(0.5)
    else:
        raise RuntimeError("PostgreSQL startup failed")

    migrations = sorted(MIGRATIONS.glob("V*__*.sql"), key=lambda p: int(p.name[1:].split("__")[0]))
    for db in ("clean", "upgrade", "restored"):
        execute("createdb", "-U", "postgres", db)
    for db in ("clean", "upgrade"):
        for migration in migrations:
            print(db, migration.name, flush=True)
            sql(db, migration, transaction=True)
            if db == "upgrade" and migration.name.startswith("V1__"):
                sql(db, HERE / "seed.sql")
        if db == "clean":
            sql(db, HERE / "seed.sql")
        sql(db, HERE / "checks.sql")
        vectors = HERE.parent / "decision/vectors.sql"
        if vectors.is_file():
            sql(db, vectors)
    execute("pg_dump", "-U", "postgres", "-Fc", "-f", "/tmp/snapshot", "upgrade")
    execute("pg_restore", "-U", "postgres", "-e", "-d", "restored", "/tmp/snapshot")
    sql("restored", HERE / "restore.sql")
    print("PASS PostgreSQL clean, upgrade and restore")


def main():
    container = subprocess.check_output([
        "docker", "run", "--rm", "-d", "--network", "none",
        "-e", "POSTGRES_HOST_AUTH_METHOD=trust", IMAGE,
    ], text=True).strip()
    try:
        exercise(container)
    finally:
        subprocess.run(["docker", "rm", "-f", container], check=True)


if __name__ == "__main__":
    main()
