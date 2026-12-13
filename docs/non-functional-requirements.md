# Non-functional requirements

[The SLO map](runbooks/slo-map.yaml) expands all 22 NFR rows in [traceability](traceability.csv). It derives targets from §17 and assigns a statistic, denominator, window, owner, test, evidence path and escalation procedure. Values remain proposed until measured. The gate validates coverage and comparability only.

For each run, retain the manifest digest, traffic mix, eligible population, failure counts, window and raw distribution. Include cold and degraded calls, report timeouts and percentiles separately, and compare paired workloads only. Treat any financial or scope violation as a release stop even if aggregate latency meets target. Escalate to the mapped owner, quarantine affected output and exercise the recovery step before resuming. Unavailable measurements stay BLOCKED.

Use [the threat model](threat-model.md) for restore and deletion preconditions, and [benchmark rules](benchmark-spec.md) for trial design.
