# Experiment crosswalk

All experiments are NOT_STARTED. Follow the E identifiers in [traceability](../../docs/traceability.csv) to exact owners, expected comparisons and gates. Join the hypothesis column to [the reference register](../register.json) and [decision rules](../../docs/research-hypotheses.md).

| Experiments | Hypotheses | Comparison |
|---|---|---|
| E01–E03, E07–E09 | H-TRUST, H-GRAPH | Rules, logistic, boosting, calibration, cold start and held-out campaigns |
| E04–E05, E10, E13–E14 | H-GRAPH, H-EFF | Temporal aggregates, message passing, cache and streaming baselines. E14 is conditional |
| E06 | H-CTX | Incremental value of voluntarily supplied context |
| E11, E15 | H-MAS, H-OPS | Manual, deterministic, single-agent and AG0–AG7 alternatives |
| E12, E20 | H-UX, H-OPS | Warning, usability and incident response tasks |
| E16–E19 | H-TRUST, H-OPS | Perturbation, corrections, policy replay, selective labels and reconciliation |
| E21 | H-OPS, H-EFF | Combined load and failure, security and accessibility suites |

Before any run, store the frozen study plan, manifest, rights checks and rubric with the experiment ID. Record paired results, source commit, environment, uncertainty, failures, cost and independent review separately. No placeholder measurements.
