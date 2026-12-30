# Evidence and release decisions

[The specification](../SPEC.md) and [plan](plan/01-contract-review.md) require both executable evidence and approval. Local CI runs the same entry point as the checked-in workflow in a fresh Git clone with full history. No Git remote is configured. No GitHub-hosted run or third-party certification is claimed.

| Gate | Evidence and status |
|---|---|
| A · Contract Alpha | **PASS** on [9da883df](../evidence/A/9da883df80b92c68ca2b9f05aacfb99860aa1368/local-01/manifest.json). User approved the sandbox ADRs and K1–K7 on 2026-12-16. Independent reviewers accepted the corrected contract scope. |
| B · Financial Safety | **IN_PROGRESS**. [Integrated sandbox evidence](../wp/validation/README.md) covers payment controls, concurrent retries, grant expiry and revocation, replay and reconciliation. Technical review of those cases is separate from formal approval of the [full checklist](plan/04-validation-release.md). |
| C · Data and evaluation | **IN_PROGRESS**. [Frozen synthetic B0–B2 evaluation](../wp/validation/aggregate.json) failed the joint targets. Data rights, independent external labels and the remaining mandatory comparisons are open. |
| D · Investigation | NOT_STARTED. The deterministic worker boundary and six-case adversarial suite pass locally. The recorded 40 AG0–AG7 trial records are `INCONCLUSIVE` overall because provider, topology, human participants and independent assessment are unavailable. |
| E · Operational release | NOT_STARTED. Requires combined workloads, recovery and the complete dossier. |
| Real pilot | BLOCKED_REAL_PILOT. No external access, real customers or payment authority. |

## Latest local execution boundary

The latest local `gate_a.py` attempt passed Ruff check and format, OpenAPI, Python/TypeScript/Java shared vectors and the 17 contract tests. It stopped at `tests/db/run.py` with `FAIL Docker Linux engine unavailable; start Docker Desktop before database integration` after the bounded five-second SDK preflight. This run does not replace the historical clean-checkout Gate A evidence above and does not change the formal Gate B–E statuses.

## Reproduce the A checks

The [clean-run excerpt](../evidence/A/9da883df80b92c68ca2b9f05aacfb99860aa1368/local-01/runner.txt) records 17 passing contract tests, 95 OpenAPI operations, 55 decisions, 24 projection, advisory and error cases, and 12 replay cases. Flyway validated all eight migrations on a new PostgreSQL database and on a seeded V1 upgrade. Restore, Gitleaks and OSV passed. A [separate negative run](../evidence/A/9da883df80b92c68ca2b9f05aacfb99860aa1368/local-01/negative.txt) rejected an extra specification, a changed event schema and a stale index.

The tested commit is `9da883df80b92c68ca2b9f05aacfb99860aa1368`. The following evidence commit records results without changing the executable build. In [traceability](traceability.csv), filter `gate_a_status` for PASS and follow `gate_a_evidence` to the record for each of 57 rows. Multi-gate requirements retain their separate overall status. Refer to the [implementation status](implementation-status.md) for the remaining runtime checks.

Run `python gate_a.py` using [the pinned setup](../README.md). It runs without regeneration. The [contract index](contract-index.json) contains the exact source revision, SHA-256, owners, tests and artifact digests. See [ADR-001–030 and K1–K7](adr/README.md), [the product analysis](industry-analysis.md), [research register](research.md) and [threat model](threat-model.md).

The structural manifest check is `python scripts/release_manifest.py`. A release tag must use `python scripts/release_manifest.py --require-ready`, which fails unless the production manifest and its observability, backup and identity policy artifacts are all marked `ready`. The current candidate intentionally fails this release-only check while Docker integration, SLO and production operations remain open.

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
4. Independent code review passed the corrected WP01 regressions. Security review of 610dfe2d requested a clean run and evidence. Fresh clones of 610dfe2d and f29668e0 passed. Independent QA checked 69 references, six host pairs, 275 source rows and 85 artifact digests on the expanded build.
5. Business review found that the active specification still permitted service reads of full decisions and the receipt lacked safe exception metadata. Restricted reads to assigned analysts and added safe exception codes with the eligible completion time for the backup wait. Added discovery prompts about permitted evidence and operational deadlines. Independent recheck on 9da883df passed all nine receipt states and 72 combinations of codes and eligibility, 95 API operations and seven boundary tests.
6. The user explicitly approved the sandbox ADRs and K1–K7 on 2026-12-16. The decision covers the contract scope, including ADR-024–030. No customer interviews or live operations were approved.

## Scope limits

The [post-Alpha regression](plan/08-verification.md) on `443c899` covers the amended partner ID contract. It preserves the approval scope and historical evidence above. This run grants no additional authority.

The Alpha administrative harness supplies trusted facts for SQL parity. Its canonical JSON function is restricted to the vector domain. V9 and V10 add separate wallet entry points for the sandbox service. The original privileged journal and decision helpers remain restricted. The [WP02 run](../wp/WP02/exit.md) exercises live ledger concurrency using synthetic identities, local advisory responses and a trusted review fixture. External identity integration, durable external journal, physical cache/graph/object deletion, model selection and measured usability remain open.
