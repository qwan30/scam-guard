# WP08 investigation workflow

## HOLD queue integration in progress

WF-03, WF-04, FR-16, FR-31 and FR-42 have partial coverage. V12 and CaseController expose the queue, case detail, assignment and intent links. The queue orders by SLA deadline and UUID so overdue cases remain visible. Signed cursors bind tenant, actor and collection. Analysts with CASE_QUEUE can see unassigned open cases and their own cases. Only the assignee can read intent links. Handover cuts off the former assignee, including replay. The assignment transaction advances the open review revision, records history, audit and outbox, and leaves the transfer held.

## Local evidence

Before implementation the HTTP runner failed at the consumer denial assertion. Independent review identified a broken regex replacement in the shared contract checker. The corrected checker normalizes both transfer and case UUID paths. Independent re-review passed after batching timeline reads by page and confirming ordered history across handover. The verdict covers the HOLD queue slice only.

Rebuild with `mvn -B -ntp -f services/core/pom.xml clean package` and run the following from the repository root with assertions enabled and the WP02 database dependencies installed.

- `python tests/cases/run_cases.py` passed against PostgreSQL 16.13 after Flyway V12. Two analysts raced for one case. One received 200, the other 404. The run checked handover, withdrawn role, stale ETag, replay, one audit entry, updated review revision, signed pagination, intent access and event schemas.
- `python tests/payee/run_payee.py` passed recipient checks on the same JAR.
- `python tests/wallet/run.py` passed wallet regressions including competing debits, JVM crash, replay and receipt checks.

Maven reported 31 tests, zero failures, errors or skips. JAR SHA-256 was BCC323F34C2AE063EFC89AD03F7D473E5C2568CF5C57CCA3AB0D8531A42A604A.

The HOLD fixture still uses deterministic scoring. Proposal and independent approval, grouping, report drilldown, export, escalation, workload prioritization, large-volume plans, accessibility and UI evaluation remain open. This run grants no release gate.

## K1 decision access

The consumer denial assertion failed before the endpoint existed. V13 checks the active session and analyst grant, locks the assigned case and active membership for the read, and journals successful reads without copying decision contents to audit. The immutable decision ID selects its own representation. This covers the read side of FR-20. It confers no approval authority.

The rebuilt JAR SHA-256 was BBE6799788076DAD67BB5B25AFA9EAE7C2CB8C004AB0CDC1F8F1CBB9AD5FCA4F. Maven passed 31 tests. An independent run of **python tests/cases/run_decision.py** against PostgreSQL 16.13 verified the response schema, consumer denial, unassigned and cross-tenant denial, handover, inactive membership, audit count and session revocation. Independent source review found no actionable issues. The wallet regression results above belong to the V12 candidate.
