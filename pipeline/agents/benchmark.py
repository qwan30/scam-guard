from __future__ import annotations

import json
from pathlib import Path

from .adversarial import run_adversarial_suite, run_agent_benchmark, suite_passed


def main() -> None:
    adversarial = run_adversarial_suite()
    if not suite_passed(adversarial):
        raise SystemExit("adversarial suite failed")
    report = run_agent_benchmark(trials=5)
    payload = {
        "adversarial": [
            {
                "scenario": item.scenario,
                "status": item.status,
                "reason": item.reason,
            }
            for item in adversarial
        ],
        "benchmark": {
            "manifest_hash": report.manifest_hash,
            "verdict": report.verdict,
            "records": [
                {
                    "route": item.route,
                    "trial": item.trial,
                    "status": item.status,
                    "reason": item.reason,
                }
                for item in report.records
            ],
        },
    }
    output = Path(__file__).parents[2] / "wp" / "WP09" / "adversarial-benchmark.json"
    output.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"wrote {output} verdict={report.verdict} records={len(report.records)}")


if __name__ == "__main__":
    main()
