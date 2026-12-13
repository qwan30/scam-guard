# Evidence and release decisions

Only the sandbox engineering scope of A is under review. [The specification](../SPEC.md) and [plan](plan/01-contract-review.md) require both executable evidence and approval before downstream release. The approval column below is separate from the test result. A clean local run executes the CI entry point in a fresh clone with full Git history. No remote is configured. No GitHub-hosted run or external signature is claimed.

| Gate | Evidence and status |
|---|---|
| A · Contract Alpha | First clean CI run passed on 610dfe2d. Expanded host comparison, research index and final review require the next run. Owner sign-off pending. |
| B · Financial Safety | NOT_STARTED. Requires the live wallet, command authority checks and transaction races. |
| C · Data and evaluation | NOT_STARTED. Requires actual rights, frozen workloads, independent labels and experiments. |
| D · Investigation | NOT_STARTED. Requires actual agents, independent assessment and negative safety tests. |
| E · Operational release | NOT_STARTED. Requires combined workloads, recovery and the complete dossier. |
| Real pilot | BLOCKED_REAL_PILOT. No external access, real customers or payment authority. |

## Reproduce the A checks

Run `python gate_a.py` using [the pinned setup](../README.md). It runs without regeneration. The [contract index](contract-index.json) contains the exact source revision, SHA-256, owners, tests and artifact digests. See [ADR-001–030 and K1–K7](adr/README.md), [the product analysis](industry-analysis.md), [research register](research.md) and [threat model](threat-model.md).

| Step | Regression | What the check establishes |
|---|---|---|
| A0 | RC-T18 | alpha.inventory checks the single active source, 275 trace rows, regenerated artifacts and index. test_drift_and_duplicate rejects ambiguity and a changed digest. |
| A1 | RC-T05 | tests/contract/test_alpha.py compares the seed and command inventory, omissions, all 1,714 state-command pairs, missing facts, 50 deterministic walk seeds and posting races. |
| A1 | RC-T09 | tests/db/associations.sql and restore.sql validate unique active links, revision history, reconstruction from the junction and absence of reports.case_id. |
| A2 | RC-T01 | tests/decision/run.py compares shared decisions in Python, TypeScript and Java. tests/db/run.py applies them through V7, including actual accepted inserts and round trips. |
| A2 | RC-T03 | tests/api/run.py, decision replay vectors and tests/db/fences.sql check changed payload, scope, expired results, ACL, recovery and stale lease. Gate B owns live 32-client effects. |
| A2 | RC-T07 | OpenAPI, error schema and test_failure_injection distinguish business denial, degraded results, stored retry and 503. Projection vectors reject private fields. |
| A2 | RC-T17 | Rebuild OpenAPI 3.1.1 in memory. Validate every operation, security scheme, command reference, version precondition and bundled decision schema. |
| A3 | RC-T08 | alpha.events tests two-way readers, unknown versions, gaps, duplicate occurrence, replay and CloudEvents round trips. Compare actual database outbox rows with published schemas. |
| A4 | RC-T04 | tests/db/checks.sql validates forced RLS, tenant-scoped keys and same IDs. alpha.security tests 12 store boundaries with scoped facts and denial after revocation. Non-PostgreSQL checks are contract models. |
| A4 | RC-T06 | Verify owner-only receipt, removal proof, immutable completed impacts and an independent journal over restored synthetic data. Physical provider cleanup remains at E. |
| A5 | Evaluation | alpha.lab rejects drift, missing fields, self-review and omitted failures. The SLO map covers 22 NFRs. No experimental results were generated. |
| A6 | Gate review | Run lint, formatting, strict TypeScript, JSON Schema, OpenAPI, Java, Python, PostgreSQL, source drift, secrets and dependency checks against a committed checkout. Preserve independent findings and outcomes. |

## Review history

1. Initial tests failed before the Alpha package existed. Database tests then exposed direct snapshot mutation and a SQL comparison bug. Tightened application grants and corrected JSON comparisons.
2. Independent review rejected the first passing suite. It identified stale evidence state, missing adapter detection, unsafe replay scope, ID and digest parity, expiry and grant binding, unverified deletion and mutable claim records. Added failures for each class and moved decision persistence validation into the migration.
3. Independent retest found a changed payload could be accepted after parking. It also identified malformed UUIDs and incomplete lease renewal coverage. Preserve identity before parking, reject invalid IDs, and verify heartbeat, fencing and seven days from completion.
4. Independent code review passed the corrected WP01 regressions. Independent security review of 610dfe2d found no remaining K1–K7 P0 in the reviewed engineering scope and required a clean run and evidence. Risk and Product approval are separate from agent review.

## Scope limits

The local administrative harness supplies trusted facts for SQL parity. Its canonical JSON function is restricted to the vector domain. No application grant enables privileged decision or posting helpers. A real identity adapter, durable external journal, physical cache/graph/object deletion, live ledger concurrency, model selection and measured usability remain explicit later-gate work.
