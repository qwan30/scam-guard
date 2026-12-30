"""One-second open-loop transfer creation burst on a disposable wallet."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from math import ceil
import os
from pathlib import Path
from time import monotonic, sleep

import requests

from run import check, check_journal, create, sandbox, send, transfer, uid

RATE = int(os.environ.get("CAPACITY_RATE", "200"))
CLIENTS = int(os.environ.get("CAPACITY_CLIENTS", "32"))
POOL_SIZE = int(os.environ.get("WALLET_DB_POOL_SIZE", "64"))
if RATE < 1 or CLIENTS < 1:
    raise ValueError("CAPACITY_RATE and CAPACITY_CLIENTS must be positive")
if POOL_SIZE < 1:
    raise ValueError("WALLET_DB_POOL_SIZE must be positive")


def attempt(wallet, due, index):
    start = monotonic()
    try:
        fixture = 101 + (index % 32)
        payer = f"50000000-0000-4000-8000-{fixture:012d}"
        response = wallet.call(
            "/transfers", transfer(fixture, payer_account=payer), key=uid()
        )
        end = monotonic()
    except requests.RequestException as exc:
        status = type(exc).__name__
        end = monotonic()
    else:
        status = str(response.status_code)
        if response.status_code == 201:
            data = check(response, 201)
            status = data["operational_status"] + "/" + str(data["action"])
    return dict(
        status=status, queue_ms=(start - due) * 1000, elapsed_ms=(end - due) * 1000
    )


def probe(wallet):
    for _ in range(10):
        assert create(wallet).json()["action"] == "ALLOW"
    with ThreadPoolExecutor(max_workers=CLIENTS) as pool:
        start = monotonic()
        futures = []
        for i in range(RATE):
            due = start + i / RATE
            sleep(max(0, due - monotonic()))
            futures.append(pool.submit(attempt, wallet, due, i))
        rows = [f.result() for f in futures]
    wall = monotonic() - start
    lat = sorted(r["elapsed_ms"] for r in rows)
    metrics_url = wallet.url.removesuffix("/api/v1") + "/actuator/metrics"
    metrics_response = requests.get(metrics_url, timeout=5, verify=wallet.verify)
    assert metrics_response.status_code == 200
    content_type = metrics_response.headers["Content-Type"].replace(" ", "").lower()
    assert content_type == "text/plain;version=0.0.4", metrics_response.headers
    core_metrics = [
        line
        for line in metrics_response.text.splitlines()
        if line.startswith(("core_requests_total{", "core_request_duration_seconds_"))
    ]
    return dict(
        offered=RATE,
        clients=CLIENTS,
        pool_size=POOL_SIZE,
        seconds_to_drain=wall,
        core_metrics=core_metrics,
        statuses=dict(Counter(r["status"] for r in rows)),
        valid_400ms=sum(
            r["status"] == "OK/ALLOW" and r["elapsed_ms"] <= 400 for r in rows
        ),
        latency_ms={f"p{q}": lat[ceil(len(rows) * q / 100) - 1] for q in (50, 95, 99)},
        samples=rows,
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    with sandbox(tls=True) as wallet:
        allowed = create(wallet, 1, 5_000_000)
        warning = create(wallet, 2, 5_000_000)
        assert (
            allowed.json()["action"] == "ALLOW" and warning.json()["action"] == "WARN"
        )
        assert check(send(wallet, warning, "cancel"), 200)["state"] == "CANCELLED"
        key = uid()
        receipt = check(send(wallet, allowed, key=key), 200)
        assert (
            receipt["state"] == "POSTED"
            and check(send(wallet, allowed, key=key), 200) == receipt
        )
        print("PASS equal 5M VND ALLOW replay and WARN cancel")
        report = probe(wallet)
        assert (
            wallet.sql(
                "SELECT count(*) FROM ledger_postings WHERE transfer_id IS NOT NULL"
            )
            == "1"
        )
        check_journal(wallet)
        target = Path("build/create-probe.json")
        target.write_text(json.dumps(report, indent=2), encoding="utf8")
        print(json.dumps({k: v for k, v in report.items() if k != "samples"}))
