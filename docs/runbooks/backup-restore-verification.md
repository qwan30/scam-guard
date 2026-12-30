# Backup and restore verification

This procedure is for a synthetic sandbox restore clone. It does not authorize a production cutover or prove provider backup expiry.

## Preconditions

- Quiesce writers, relays and workers.
- Use a new database name prefixed with `sg_restore_` and a private object-store clone.
- Keep the independent deletion journal mounted and keep `RESTORE_DSN`, `RESTORE_KEY` and `RESTORE_PIN` outside all snapshots.
- Record the source cutoff, database checksum, object inventory digest and journal digest before restore.

## Procedure

1. Export the newest authenticated privacy checkpoint with `python -m pipeline.evidence.restore export <file>`.
2. Store its SHA-256, tenant and cutoff in a separate recovery record. Reject an older or mismatched pin.
3. Restore the database and object tree into the offline clone. Disable API access and provider traffic.
4. Run `python -m pipeline.evidence.restore replay <file>` for every tenant.
5. Verify the journal identity, tombstones, object digests, owner receipts, authorization fences and ledger control totals.
6. Confirm that withdrawn evidence is not readable and that a restored snapshot cannot resurrect a stale authorization.
7. Record elapsed restore time, lost commit interval, checksum results, missing items and the exact command output. Keep the clone isolated on any mismatch.

## Exit criteria

The restore is a pass only when all checks are green and the independent reviewer signs the evidence record. RPO ≤15 minutes and RTO ≤30 minutes are targets from NFR-10. They must be measured in the selected environment, including failures, before being claimed.

The existing synthetic evidence is [WP12 restore-run.txt](../../wp/WP12/restore-run.txt). It verifies the offline replay fence and deletion state. It does not verify production backup retention, cross-region storage or automated failover.
