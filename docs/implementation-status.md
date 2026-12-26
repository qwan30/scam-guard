# Implementation status

[WP02 Core wallet](../wp/WP02/exit.md) passed local sandbox checks and independent re-review on `8e4638a`. Gate B is in progress. The [pre-WP02 review](plan/06-pre-wp02.md) and [assessment ID regression](plan/08-verification.md) on `443c899` remain historical records. Partner routing, context joins and independently verified APP labels are still pending.

**WP01 passed Gate A** on the sandbox build `9da883df`. Read [release gates](release-gates.md) for the run evidence and approval state. The [275-row trace](traceability.csv) records Gate A checks separately from later end-to-end acceptance.

| Work package | Implemented boundary | Pending runtime work |
|---|---|---|
| WP01 | Active source, hypotheses, references, ADRs, index, CI and all seven contract groups | Complete for Alpha. Buyer interviews remain unvalidated. |
| WP02 | **PASS · Core sandbox**. Authenticated wallet, transfer state machine, decision and control checks, fenced VND posting, audit, outbox, receipts and replay | Integration with the other Gate B packages remains open. See [test results and limits](../wp/WP02/exit.md). |
| WP03 | [In progress](../wp/WP03/progress.md) with [1M fixture audit](../wp/WP03/benchmark-fixture.json), [paced simulator playback](../wp/WP03/playback.txt), atomic registry withdrawal and offline lineage invalidation, Parquet publication, [live same-ID recovery](../wp/WP12/redelivery-run.txt), [owner-approved redrive](../wp/WP12/redrive-run.txt), [Kafka checkpoint recovery](../wp/WP03/stream-v29.txt), Redis parity and [signed replay cache](../pipeline/features/README.md) | Complete isolation, lineage, replay, independent review and integrated acceptance |
| WP04 | [In progress](../wp/WP04/progress.md) with authenticated mock-directory recipient verification, purpose-specific consent grant and withdrawal, owner epoch, Unicode result handling and signed HTTPS image intake through the submitted outbox event, owner receipts, online image/result purge and versioned candidate binding with revocation, expiry and [directory-backed context checks](../wp/WP04/context-run.txt) | Integrated risk use, broader lineage, backup verification and orphan recovery |
| WP05 | [In progress](../wp/WP05/progress.md) with [K4 timeout and transaction recovery](../wp/WP05/k4-run.txt), bounded advisory concurrency, timeout, fallback, control and decision persistence from the sandbox Core plus [versioned sandbox signals](../wp/WP05/authority-run.txt) and offline B0–B2 development fitting and calibration plus [isolated shadow scoring](../wp/WP05/shadow-run.txt) | Online features, approved policy and model registry, integrated scoring and independent evaluation |
| WP06 | [In progress](../wp/WP06/progress.md) with tenant-scoped PostgreSQL image jobs, isolated Vietnamese OCR, local QR fixtures, payment field extraction, redacted results and ready events | Text checks, cancellation and deletion beyond the image and OCR stores, model comparison and independent evaluation |
| WP07 | Temporal graph and evaluation interfaces | B3/B3a/B4/B4a, baselines and calibration |
| WP08 | [In progress](../wp/WP08/progress.md) with live HOLD queue, assignment, intent links, assigned-analyst decision access, human dispositions and historical capacity and workload-based reviewer assignment and [incident lifecycle](../wp/WP10/incident-run.txt), [independent appeal review](../wp/WP10/appeal-run.txt) | Review opening, grouping, escalation, shift metrics, query plans and investigation UI |
| WP09 | Investigation state and capability constraints | Actual agent runtime, verifier and adversarial suites |
| WP10 | [In progress](../wp/WP10/progress.md) with a Vietnamese loopback wallet, eight [Chrome transfer scenarios](../wp/WP10/browser-run.txt), controls, cancellation, K4 reload, receipts and [two staff review outcomes](../wp/WP10/review-run.txt) and [payment inbox](../wp/WP10/notifications-run.txt) with [scheduled dispatch and Kafka replay](../wp/WP10/schedule-run.txt) and [incident support](../wp/WP10/incident-run.txt), [appeal submission and tracking](../wp/WP10/appeal-run.txt) | Evidence supplements, reports, durable sessions, full accessibility and user evaluation |
| WP11 | [In progress](../wp/WP11/progress.md) with scoped human review grants | Fresh risk inputs, promotion service, canary measurement and rollback |
| WP12 | Financial journal, retention and correction schema, [offline consent and image restore](../wp/WP12/progress.md) and [Core and live control totals](../wp/WP12/live-reconcile.txt) and [signed provider checks](../wp/WP12/provider-run.txt) and [durable observations](../wp/WP12/observation-run.txt), [admin reads](../wp/WP12/admin-run.txt), [pinned queue](../wp/WP12/queue-run.txt), [assigned exception approvals](../wp/WP12/exception-run.txt), [escalation and settlement](../wp/WP12/outcome-run.txt), [approved balance rebuild](../wp/WP12/balance-run.txt), [balance closure and Kafka delivery](../wp/WP12/closure-run.txt), [approved compensation and linked closure](../wp/WP12/compensation-run.txt), [participant separation and owner checks](../wp/WP12/separation-run.txt), [missing event recovery](../wp/WP12/redelivery-run.txt), [scoped financial DLQ redrive](../wp/WP12/redrive-run.txt), [lost inbox recovery](../wp/WP12/offset-run.txt), [V42 Kafka and compensation regression](../wp/WP12/v42-stream-run.txt) | Nonfinancial quarantine handling, scheduling and job controls, other discrepancy resolution, corrections, full recovery and broader staff identity isolation |
| WP13 | Manifest, study plan and cost interfaces. The 90-day scale fixture has no mature validation or calibration labels at the next split | Frozen workloads and measured comparisons |
| WP14 | SLO map, isolation and release checks | Telemetry, recovery and security validation |
| WP15 | No release claim | Full demonstrations, limitations and dossier |

## WP02 acceptance

| Dimension | Evidence on 2026-12-16 |
|---|---|
| Specified | [SPEC WP02](../SPEC.md#L404) and [delivery criteria](plan/02-delivery.md#wp02--core--sổ-cái-và-danh-tính-thao-tác). The WP02 row in the trace covers T-WP02 only. |
| Implemented | [Java service](../services/core/src/main/java/sentinel), migrations V9 and V10, [runner](../tests/wallet/run.py) and CI step after Gate A. |
| Tested | 31 Java tests plus live HTTP, PostgreSQL, independent journal checks, policy changes, approval revocation and restart with a lost response. [Review history](../wp/WP02/decision.tsv). |
| Measured | 32 concurrent creates and 32 confirms on a shared operation yielded one posting and one stored receipt. Two competing debits yielded one success and one 422. No invariant violation observed in this run. No throughput or latency claim. |
| Blocked | Gate B still needs cross-package fixtures, evidence, policy, case, governance and reconciliation runs. Pilot use remains blocked. |
| Deferred to owners | WP03 data and stream, WP04 evidence, WP05 scoring, WP08 workflow, WP10 UI, WP11 policy lifecycle, WP12 corrections and recovery, WP14 operational checks. |

The [delivery sequence](plan/02-delivery.md) remains intact. Gates B through E have no runtime pass.
