# Implementation status

[Pre-WP02 review](plan/06-pre-wp02.md) · The [assessment ID correction](adr/031-assessment-id.md) passed [local contract regression](plan/08-verification.md) on `443c899`. Runtime routing, context joins and independently verified APP labels are still pending. No work package or gate status changed.

**WP01 passed Gate A** on the sandbox build `9da883df`. Read [release gates](release-gates.md) for the run evidence and approval state. The [275-row trace](traceability.csv) records Gate A checks separately from later end-to-end acceptance.

| Work package | Implemented boundary | Pending runtime work |
|---|---|---|
| WP01 | Active source, hypotheses, references, ADRs, index, CI and all seven contract groups | Complete for Alpha. Buyer interviews remain unvalidated. |
| WP02 | Decision, transfer, ledger, errors and replay | Authenticated transaction path and live races |
| WP03 | Events, isolation and data contracts | Seeded world, streaming, lineage and independent truth |
| WP04 | Evidence scope, revocation and deletion | Upload, processing, physical deletion and faults |
| WP05 | Advisory, controls, timeout and fallback | Online features and policy evaluation |
| WP06–07 | Evaluation interfaces | Baselines, graph, evidence models and calibration |
| WP08 | Membership, case and report schema | Live queues, query plans and investigation workflow |
| WP09 | Investigation state and capability constraints | Actual agent runtime, verifier and adversarial suites |
| WP10 | Consumer projection and control requests | Accessible end-to-end consumer UI |
| WP11 | Registry approval and epoch requirements | Promotion service, canary measurement and rollback |
| WP12 | Financial journal, retention and correction schema | Reconciliation, corrections and compensation |
| WP13 | Manifest, study plan and cost interfaces | Frozen workloads and measured comparisons |
| WP14 | SLO map, isolation and release checks | Telemetry, recovery and security validation |
| WP15 | No release claim | Full demonstrations, limitations and dossier |

The [delivery sequence](plan/02-delivery.md) remains intact. Gates B through E have no runtime pass. A real pilot is blocked.
