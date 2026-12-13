import csv
from hashlib import sha256
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, ValidationError, FormatChecker

from . import encoded

SLIS = [
    (
        "p95/p99 end-to-end Risk ms",
        "all valid calls incl timeout",
        "healthy + mixed 15 min",
        "risk-timeout",
    ),
    ("false merges or rewrites", "independent identity pairs", "E16", "authority"),
    ("verified bound revisions", "all evidence used", "E16", "authority"),
    ("false interventions by action", "mature negatives", "E17", "model"),
    (
        "sum squared probability errors and bin gaps",
        "calibrated eligible examples",
        "E07",
        "model",
    ),
    (
        "supported claims and valid reasons",
        "checkable claims and decisions",
        "E15",
        "agent",
    ),
    (
        "valid timely responses incl explicit degraded",
        "all eligible requests",
        "healthy + mixed 15 min",
        "risk-timeout",
    ),
    (
        "invalid postings or stale commits",
        "all tested commits",
        "B and recovery",
        "ledger",
    ),
    (
        "p95 propagation and correction seconds",
        "expected changes incl delayed",
        "sustained + correction",
        "authority",
    ),
    (
        "recovery duration and lost commit interval",
        "each durable restart and full loss",
        "fault until verified recovery",
        "restore",
    ),
    (
        "p95 query latency, events processed",
        "scoped queries and elapsed seconds",
        "1M attempts, 15 min",
        "queue",
    ),
    ("successful tasks", "assigned tasks by study cohort", "E20", "ux"),
    ("unauthorized effects or leaks", "all isolation probes", "A D E", "privacy"),
    (
        "all run costs incl failures",
        "eligible thousands and correct cases",
        "fixed benchmark",
        "agent",
    ),
    ("cohort positives detected", "mature positives by holdout", "E09", "model"),
    (
        "p95 create and commit ms",
        "attempts excluding human duration",
        "mixed 15 min",
        "risk-timeout",
    ),
    (
        "repeat successes and propagated errors",
        "assigned runs incl timeout",
        "E15",
        "agent",
    ),
    (
        "overdue and unserved cases",
        "eligible arrivals by lane",
        "staffed simulated shift",
        "queue",
    ),
    (
        "unexplained differences",
        "closed-period items and amounts",
        "after recovery",
        "ledger",
    ),
    ("covered branches", "all critical branches per module", "each build", "build"),
    (
        "fenced decisions and timely purges",
        "affected pending and eligible artifacts",
        "at commit and 24h",
        "privacy",
    ),
    (
        "complete linked traces",
        "synthetic release traces incl failures",
        "E21",
        "telemetry",
    ),
]
PLAY = {
    "risk-timeout": "Open circuit, use approved fallback or null retry. Check authority and deadlines before recovery.",
    "authority": "Revoke critical epoch first. Rebuild projections and compare watermarks.",
    "model": "Stop promotion, rollback approved artifact and inspect mature cohorts.",
    "agent": "Cancel run, disable route, revoke credentials, check spend and reverify sources.",
    "ledger": "Stop affected writes. Recompute totals at cutoff. Require dual approval for compensation.",
    "restore": "Isolate restored state. Apply external journal, compare checksums, audit and postings before reconnect.",
    "queue": "Shed optional jobs and escalate urgent cases. Check aging, never auto-approve.",
    "ux": "Repeat keyboard and screen reader paths. Fix copy and focus, rerun tasks.",
    "privacy": "Fence sources and invalidate exports. Purge eligible derivatives, verify backup expiry.",
    "build": "Hold deployment. Restore compatible image and test schema before resuming.",
    "telemetry": "Check propagation and redaction across outbox relay. Verify correlated replay.",
}


def slo_map():
    with Path("docs/traceability.csv").open(encoding="utf-8-sig") as f:
        source = {r["id"]: r for r in csv.DictReader(f) if r["id"].startswith("NFR-")}
    result = {}
    for i, (measure, population, window, book) in enumerate(SLIS, 1):
        key = f"NFR-{i:02}"
        r = source[key]
        result[key] = dict(
            numerator_or_statistic=measure,
            denominator=population,
            window=window,
            proposed_target=r["expected"],
            owner=r["owner_wp"],
            evidence=r["evidence"],
            test=r["test_id"],
            escalation=book,
            runbook=PLAY[book],
        )
    if result.keys() != source.keys() or len(result) != 22:
        raise ValueError("unmapped SLI")
    return result


def manifest_schema():
    text = {"type": "string", "minLength": 1, "pattern": r"\S"}
    count = {"type": "integer", "minimum": 0}
    props = dict.fromkeys(
        (
            "owner reviewer commit image_digest dependency_lock model policy feature topology prompt tool "
            "label_horizon maturity_cutoff population inclusion_rule denominator_definition "
            "comparison treatment tuning_budget tool_budget cpu gpu disk network os runtime db_settings "
            "table_sizes graph_size index_sizes cache_protocol payload_distribution evidence_distribution "
            "missingness concurrent_mix arrival_pattern ramp deadlines timeouts faults retention_replay "
            "operating_point effect_margin ni_margin confidence_method cost_price_snapshot currency "
            "profile primary_endpoint subgroup_guardrails"
        ).split(),
        text,
    )
    props.update(
        dict.fromkeys(
            "dataset_hash split_hash case_pack_hash rubric_hash study_plan_hash".split(),
            {"type": "string", "pattern": "^[a-f0-9]{64}$"},
        )
    )
    props.update(
        dict.fromkeys(
            "cpu_cores ram_mb partitions measurement_seconds eligible".split(),
            {"type": "integer", "minimum": 1},
        )
    )
    props["warmup_seconds"] = count
    props.update(
        frozen_at={"type": "string", "format": "date-time"},
        include_errors={"const": True},
        seeds={"type": "array", "items": count, "minItems": 1, "uniqueItems": True},
        stochastic={"type": "boolean"},
    )
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "properties": props,
        "additionalProperties": False,
        "required": sorted(props),
        "if": {"properties": {"stochastic": {"const": True}}},
        "then": {"properties": {"seeds": {"minItems": 5}}},
    }


def compare_key(record):
    Draft202012Validator(manifest_schema(), format_checker=FormatChecker()).validate(
        record
    )
    if record["owner"] == record["reviewer"]:
        raise ValueError("self-review")
    shared = {k: v for k, v in record.items() if k not in {"treatment", "frozen_at"}}
    return sha256(encoded(shared).encode()).hexdigest()


def results_schema():
    fields = dict.fromkeys(
        ["completed", "failures", "partial", "timed_out"],
        {"type": "integer", "minimum": 0},
    )
    fields["manifest_hash"] = {"type": "string", "pattern": "^[a-f0-9]{64}$"}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "properties": fields,
        "required": sorted(fields),
        "additionalProperties": False,
    }


def check_results(record, results):
    compare_key(record)
    Draft202012Validator(results_schema()).validate(results)
    if sha256(encoded(record).encode()).hexdigest() != results["manifest_hash"]:
        raise ValueError("unfrozen workload")
    if (
        sum(results[k] for k in ("completed", "failures", "partial", "timed_out"))
        != record["eligible"]
    ):
        raise ValueError("missing outcomes")


def exercise():
    props = manifest_schema()["properties"]
    data = {k: 1 if p.get("type") == "integer" else "a" * 64 for k, p in props.items()}
    data.update(
        frozen_at="2026-12-13T00:00:00Z",
        reviewer="independent",
        eligible=4,
        include_errors=True,
        seeds=list(range(5)),
        stochastic=True,
    )
    key = compare_key(data)
    assert key == compare_key(data | {"treatment": "candidate"})
    for k in ["ram_mb", "measurement_seconds", "partitions"]:
        assert key != compare_key(data | {k: 2})
    outcomes = dict(
        completed=1,
        failures=1,
        partial=1,
        timed_out=1,
        manifest_hash=sha256(encoded(data).encode()).hexdigest(),
    )
    check_results(data, outcomes)
    for bad in [outcomes | {"failures": 0}, outcomes | {"manifest_hash": "0" * 64}]:
        try:
            check_results(data, bad)
        except ValueError:
            continue
        raise AssertionError("missing failures or changed input")
    for bad in [
        data | {"failures": 0},
        data | {"seeds": [1]},
        data | {"include_errors": False},
        {k: v for k, v in data.items() if k != "cpu"},
    ]:
        try:
            compare_key(bad)
        except (ValueError, ValidationError):
            continue
        raise AssertionError("invalid benchmark accepted")


def outputs():
    return {
        "contracts/benchmark/manifest.schema.json": encoded(manifest_schema()),
        "contracts/benchmark/results.schema.json": encoded(results_schema()),
        "contracts/benchmark/study-plan.yaml": yaml.safe_dump(
            dict.fromkeys(
                "hypothesis endpoint baseline candidate inclusion exclusion analysis_unit sample_size power_precision "
                "allocation counterbalancing seeds horizon missing_labels timeout withdrawal multiplicity paired_ci "
                "lift ni_margin cohort_guardrails safety stopping_rule consent adjudication proxy_status reviewer".split()
            )
        ),
        "contracts/benchmark/cost.csv": "price_date,currency,profile,eligible,reviewed,correct,cpu,gpu,tokens,storage,stream,network,analyst,reviewer,support,integration,maintenance,friction,failed_cost_included,unallocated,institution_loss_share\n",
        "docs/runbooks/slo-map.yaml": yaml.safe_dump(
            slo_map(), allow_unicode=True, sort_keys=False
        ),
    }
