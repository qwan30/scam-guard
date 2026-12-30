"""Post one synthetic payment per lite installation and verify durable replay."""

from contextlib import closing
import hashlib
import json
import os
import secrets
import subprocess
import sys
import time

import psycopg
from psycopg import sql

from local_stack import (
    STATE,
    Sandbox,
    T,
    U,
    check_profile,
    database,
    exclusive,
    live,
    local_docker,
    loopback,
    read,
    read_keys,
    save,
    wallet_environment,
)
from run import check, path, problem, send, transfer, uid
from run_evidence_requests import grant


def payment(wallet):
    def balance():
        return check(wallet.call("/wallet/accounts"), 200)["items"][0]["balance_minor"]

    name = "payment.json"
    if not (STATE / name).exists():
        save(
            name, dict(body=transfer(), create=uid(), confirm=uid(), balance=balance())
        )
    saved = read(name)
    first = wallet.call("/transfers", saved["body"], key=saved["create"])
    assert check(first, 201)["state"] == "ALLOW_READY"
    for token in (wallet.token(tenant=T[:-1] + "2"), wallet.token(user=U[:-1] + "2")):
        problem(wallet.call(path(first), token=token), 404, "RESOURCE_NOT_FOUND")
    response = send(wallet, first, key=saved["confirm"])
    receipt = check(response, 200)
    assert receipt["state"] == "POSTED"
    digest = hashlib.sha256(json.dumps(receipt, sort_keys=True).encode()).hexdigest()
    if "digest" in saved:
        assert (
            saved["digest"] == digest
            and response.headers["Idempotency-Replayed"] == "true"
        )
    else:
        save(name, dict(saved, digest=digest))
    replay = send(wallet, first, key=saved["confirm"])
    assert check(replay, 200) == check(wallet.call(path(first)), 200) == receipt
    assert replay.headers["Idempotency-Replayed"] == "true"
    assert balance() == saved["balance"] - saved["body"]["amount_minor"]
    print(
        "PASS tenant and owner isolation, explicit confirmation, single debit and receipt",
        "recovered" if "digest" in saved else "recorded",
    )


def advice(wallet):
    consent = grant(wallet)
    try:
        job = check(
            wallet.call(
                "/scam-checks",
                dict(consent_id=consent, text="Gửi mã OTP 456789 để nhận tiền."),
                key=uid(),
            ),
            202,
        )
        target = "/scam-checks/" + job["id"]
        for _ in range(60):
            result = check(wallet.call(target), 200)
            if result["status"] == "READY":
                break
            time.sleep(0.5)
        assert result["status"] == "READY" and result["advice_key"] == "VERIFY_OTP"
    finally:
        check(wallet.call(f"/consents/{consent}/withdraw", key=uid(), tag='"1"'), 200)
    expired = check(wallet.call(target), 200)
    assert expired["status"] == "EXPIRED" and set(expired) == {
        "id",
        "status",
        "version",
    }
    print("PASS consent, asynchronous check, withdrawal and filtered receipt")


def reconcile(port, make, keys):
    password = (
        read("reconcile.json")
        if (STATE / "reconcile.json").exists()
        else secrets.token_hex(32)
    )
    role = "sg_reconcile_" + T
    with psycopg.connect(
        f"postgresql://127.0.0.1:{port}/postgres",
        user="postgres",
        password=keys["postgres"],
        autocommit=True,
    ) as db:
        exists = db.execute(
            "SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)
        ).fetchone()
        statement = sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(
            sql.Identifier(role), sql.Literal(password)
        )
        if exists:
            db.execute(statement)
        else:
            db.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN PASSWORD {} IN ROLE sentinel_reconcile"
                ).format(sql.Identifier(role), sql.Literal(password))
            )
    save("reconcile.json", password)
    env = {
        k: v for k, v in os.environ.items() if not k.upper().startswith("RECONCILE_")
    }
    env.update(
        RECONCILE_SCOPE="core",
        RECONCILE_TENANT=T,
        RECONCILE_PASSWORD=read("reconcile.json"),
        RECONCILE_URL=f"postgresql://127.0.0.1:{port}/postgres?hostaddr=127.0.0.1",
    )
    run = subprocess.run(
        [make, "-s", "reconcile", "PYTHON=" + sys.executable],
        env=env,
        capture_output=True,
        check=True,
        timeout=150,
    )
    report = json.loads(run.stdout)
    assert (
        report["scope"] == "core"
        and report["payments"] == 1
        and not any(report["errors"].values())
    )
    print(
        "PASS make reconcile Core",
        report["payments"],
        "payment",
        report["postings"],
        "postings, zero discrepancies",
    )


def main(make):
    if not __debug__:
        raise RuntimeError("assertions required")
    check_profile()
    keys = read_keys(STATE)
    with exclusive("command.lock"), closing(local_docker()) as client:
        port = loopback(database(client))
        record = live(read("request.json"), port)
        assert record["workers_ready"]
        wallet = Sandbox(None, wallet_environment(keys))
        wallet.url, wallet.verify = record["url"], record["cert"]
        advice(wallet)
        payment(wallet)
        reconcile(port, make, keys)


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except Exception as error:
        import traceback

        frame = traceback.extract_tb(error.__traceback__)[-1]
        raise SystemExit(
            f"Lite test failed {type(error).__name__} at {os.path.basename(frame.filename)}:{frame.lineno}"
        ) from None
