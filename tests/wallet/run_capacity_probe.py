"""One-second open-loop transfer creation burst on a disposable wallet."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from math import ceil
from pathlib import Path
from time import monotonic, sleep

import requests

from run import check, check_journal, create, sandbox, send, transfer, uid

RATE = 200
CLIENTS = 32


def attempt(wallet, due):
    start = monotonic()
    try:
        response = wallet.call("/transfers", transfer(), key=uid())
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
            futures.append(pool.submit(attempt, wallet, due))
        rows = [f.result() for f in futures]
    wall = monotonic() - start
    lat = sorted(r["elapsed_ms"] for r in rows)
    return dict(
        offered=RATE,
        clients=CLIENTS,
        seconds_to_drain=wall,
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
