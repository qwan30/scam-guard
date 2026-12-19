# WP12 recovery and correction work

## V22 offline privacy replay

This drill covers the image and consent portion of WF-09 and NFR-21. Run tests/evidence/run_restore.py against the packaged wallet with the evidence dependencies. It uses synthetic input, a worker-created test result and a disposable PostgreSQL database. The drill copies image files and takes a pg_dump before consent withdrawal. It then purges online and reconciles the older database and object tree with a later authenticated privacy checkpoint. It checks the original receipt by HTTPS and compares ledger entry IDs, amounts, directions and posting balances.

### Operating procedure

1. Follow [purge provisioning](../../pipeline/evidence/PURGE.md). Give the dedicated login sg_restore_<tenant UUID> membership in sentinel_restore only. Protect its RESTORE_DSN and an independent base64 RESTORE_KEY of 32 random bytes outside both snapshots and journal storage. Keep the object and journal roots separate.
2. Quiesce writers, drain eligible purges and export the latest authoritative inventory for each tenant using python -m pipeline.evidence.restore export <new-file>. The file must be outside both stores. Preserve its printed SHA-256 as RESTORE_PIN in a separate trusted recovery record with the tenant and cutoff. An older valid pin cannot demonstrate freshness. If the journal or source inventory is incomplete, keep the clone isolated.
3. Restore the database to an offline sg_restore_ prefixed database and restore the matching object tree to a private clone. Disable API access, provider traffic, relays and workers. Point both RESTORE_DSN and PURGE_DSN to this clone and WALLET_OBJECT_ROOT to the cloned objects. Keep the independent journal mounted. Run python -m pipeline.evidence.restore replay <file> for every tenant. Never use an active store as the target.
4. Require all tenant jobs to succeed. Check the current authoritative revocation cutoff again before any cutover. A mismatch, missing source, unavailable store, outstanding lease, changed version or blocked derivative requires reconciliation while offline. Validate ledger, projections, outbox watermarks and other independent recovery gates before enabling traffic.

This is a tenant-scoped offline tool. It does not authorize cutover, establish elapsed backup expiry or measure disaster RPO/RTO. The synthetic fixture snapshot uses isolated disposable storage. Production backup encryption, cross-store restoration and automated cutoff tracking require separate evidence. Host administrators control the filesystem and database role assignments. The checkpoint uses AES-GCM with tenant-bound associated data. A separate digest pin detects replacement with an older authenticated file.

Review found that an already-purged database could skip checking an offline object volume. Rechecking the store marker before and after replay and forbidding checkpoint overlap address this issue.

Independent Python and code re-review passed the mount checks. The [V22 drill](restore-run.txt) rejected an absent journal record and the offline tenant volume, then verified the original owner receipt, withdrawn consent and balanced ledger after replay.
