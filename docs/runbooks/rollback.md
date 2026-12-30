# Sandbox rollback runbook

Use this runbook when a release violates a safety invariant, dependency gate, SLO, reconciliation check or privacy fence. Rollback preserves financial history and audit evidence.

## Stop and isolate

1. Declare the incident and stop the affected deploy, canary or worker route.
2. Keep the database writable only for the minimum safe control path. Disable optional risk, evidence and investigation jobs when they cause pressure.
3. Preserve the release manifest, logs, trace IDs, outbox offsets, model or policy digests and the last known-good version.
4. Revoke or fence credentials and epochs for the affected route. Do not delete ledger history or reuse a stale approval.

## Select the rollback target

- Use a previously verified image or build with a compatible schema and dependency scan.
- Roll back code, policy, model and agent artifacts independently when the evidence identifies a single cause.
- If a migration is not backward compatible, keep the schema and run the compatible reader or forward repair procedure. Never use a destructive database reset.

## Recover and verify

1. Deploy the selected target in an isolated sandbox and run the wallet smoke suite, contract tests and dependency gate.
2. Replay the affected outbox or inbox range with the original event identities. Verify idempotency and no duplicate posting.
3. Run reconciliation, deletion and authorization checks for every affected tenant.
4. Compare SLO/error-budget signals before reopening traffic. Reopen only after the incident owner and independent reviewer approve the evidence.
5. Record the final manifest, commands, checksums, residual risk and follow-up owner.

The current repository has rollback behavior in several sandbox drills, including [WP05 recovery](../../wp/WP05/k4-run.txt), [WP12 recovery](../../wp/WP12/redelivery-run.txt) and [WP12 restore](../../wp/WP12/restore-run.txt). A full deployment rollback drill remains required before any release claim.
