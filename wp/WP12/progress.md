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

## V30 scoped Core reconciliation (FR-45, NFR-08)

Provision a dedicated login named sg_reconcile_<tenant UUID> with membership only in sentinel_reconcile, no elevated attributes and no table access. Configure RECONCILE_URL with the private PostgreSQL URL, RECONCILE_TENANT with that UUID and RECONCILE_PASSWORD through the local secret environment. Set RECONCILE_SCOPE=core for this isolated drill. Run make reconcile with the project Python environment. On this Windows machine the executable is mingw32-make. Capture standard output as restricted JSON. The Python module exits 0 for a populated balanced report, 1 for discrepancies or an empty account or posting population and 2 for an unavailable check. Make propagates failure but may remap the exit code.

Each invocation reads one repeatable-read snapshot. The cutoff is the transaction start. The report includes the PostgreSQL snapshot identifier, aggregate counts, currency totals and mismatch counts. Missing and extra events are counted separately, so a changed event can produce both. On discrepancy, preserve the report, stop affected writes and investigate against the ledger under incident controls. This command has no repair or payment authority. Restrict access to the report and the service login.

Review found gaps in historical destination, receipt content and event routing checks. Both independent re-reviews passed after fixes. The [disposable database drill](reconcile-run.txt) exercised the configured Make target, cross-tenant denial, direct table denial, one opening posting and one payment, then injected discrepancies. The CLI found balance drift, a missing snapshot, wrong destination dependency, incorrect receipt amount, changed account sequence and absent posting events.

The report covers Core only. Incremental and closed-period controls, consumed projection and mock provider comparisons, approved snapshot rebuild, compensation and audited incident resolution remain open. This is insufficient for Gate B.

## Live projection extension (FR-45, NFR-08)

The [integrated drill](live-reconcile.txt) compares both financial topics with the live projection inbox by source, event ID, sequence, normalized envelope and derived posting fields. It independently compares ledger movement and sequence against every projected account. Core and projection share a PostgreSQL snapshot. Replay is excluded. Missing stream infrastructure fails the default check. The explicit core scope remains available for isolated diagnosis.

Six financial events matched across nine total events. Tests detected unpublished work, an altered delta, an altered body and deletion of a live row with its replay counterpart still present. Independent code and Python reviews passed the scoped extension. See [stream operations](../../pipeline/stream/README.md) before upgrading. This does not establish provider or closed-period reconciliation, durable recovery or approval for compensation.

## V31 signed mock provider lookup (FR-45, NFR-19)

Use RECONCILE_SCOPE=integrated with the V30 live setup, V31 migration and make reconcile. Configure RECONCILE_STATEMENT as a private JSON file and RECONCILE_PUBLIC_KEY as a separately pinned raw Ed25519 public key in hex. Place the detached binary signature beside the statement with its extension replaced by .sig. The fixture signs the exact UTF-8 bytes prefixed with the DOMAIN constant in pipeline/provider.py. The test uses a disposable local signing key. Keep signing authority separate from the reconciliation login.

The fixture treats the immutable posting UUID as its external reference. Each complete tenant statement covers all PAYMENT postings through its UTC watermark. Records bind reference, transfer_id, integer amount_minor, VND currency and SETTLED, FAILED or UNKNOWN status. Five minutes is the chosen sandbox freshness bound. Future, stale, incomplete, ambiguous or unverified statements make the integrated check unavailable. Preserve the original signed file and signature under restricted access alongside the report. The report digest identifies those statement bytes.

Investigate nonzero discrepancies by the same reference. An unknown outcome requires another signed status lookup. Never issue a payment or refund from this report. Unmatched totals use the local amount when present and provider amount for provider-only records. Age is measured from the local posting, so provider-only rows have no local age. Both amounts and the provider status remain visible alongside any other discrepancy reason.

Review identified hidden UNKNOWN statuses when a second discrepancy was present. All three regression tests failed before correction and passed after. Both independent re-reviews passed. See the [integration drill](provider-run.txt). It uses simulated signed statements, with no network settlement. It checks the current observation only. Cross-run status history, incident state, approvals, remediation and compensation remain open. The default Core and live check excludes provider data unless integrated scope is selected.

### Durable provider observations (V32, FR-45 and NFR-19 in progress)

For integrated checks set RECONCILE_RUN_ID to a fresh UUID and supply RECONCILE_OBSERVER_PASSWORD for the tenant observer. Keep the snapshot reader separate from this restricted writer. After a lost response, reuse the UUID and original signed file. The CLI verifies the stored digest and signature at the original cutoff and returns the recorded result with replayed=true. Use another UUID for a fresh observation. COMPLETED records the diagnostic run only. Discrepancies still cause a nonzero exit and a later settlement leaves prior exceptions open.

Independent review found that recomputing the cutoff broke retries. Code and Python re-reviews passed after adding recovery and a [fresh-process integration test](observation-run.txt). The trusted CLI verifies the provider signature. Database checks alone cannot authenticate a statement. Approval, audited resolution and recovery remain outstanding.

### Reconciliation reads (V33, FR-45 and NFR-19 in progress)

Use an active ADMIN grant scoped to RECONCILIATION for GET /api/v1/admin/reconciliation/runs/{id} and GET /api/v1/admin/reconciliation/exceptions. This dedicated scope keeps unrelated administrators out. The run count covers all exception states. The list uses a signed tenant and user cursor with UUID ordering. Each page is a live read. Restart the listing to include concurrent inserts before the cursor.

The [HTTP regression](admin-run.txt) uses seeded database observations. On V32 the first denial assertion failed. V33 passed with two tenants using the same subject. This drill excludes scheduling, approvals, corrections and end-to-end recovery.
Independent code and Python reviews passed after checking the final logs and the guard against disabled assertions.

### Admin reconciliation queue (V34, FR-45 and NFR-19 in progress)

1. Run the integrated CLI with a unique RECONCILE_SOURCE_REF instead of RECONCILE_RUN_ID. Supply the existing observer password and read credentials. Preserve the signed file and signature. The trusted staging process computes the comparison in the original database snapshot. A discrepancy exit of 1 still stages a source. Exit 2 means unavailable.
2. Send the returned source_ref and as_of from source to POST /api/v1/admin/reconciliation/runs with the scoped administrator session, X-Request-ID and a fresh Idempotency-Key. Keep the digest separately. A 202 response identifies the queued job. Reuse the same key and body after a lost response. Replays return the original job. GET the run for current state. Each source can be consumed once. A new cutoff requires a new snapshot.
3. In a separate process set RECONCILE_WORKER=once with RECONCILE_URL, RECONCILE_TENANT and RECONCILE_OBSERVER_PASSWORD. Run python -m pipeline.reconcile. Repeat to drain. Null means no unlocked pending row. Exit 0 indicates an idle or completed worker, 1 a failed job, 2 an unavailable operation. Check exception_count even on completion. The worker verifies the pinned report and materializes its exceptions. It cannot reconstruct a past snapshot from current balances.
4. QUEUED, RUNNING and the terminal state each write audit and outbox records. A tenant observer login identifies the worker. A transaction locks one queued row through completion with SKIP LOCKED. RUNNING is visible in the event history. A rollback releases the row and restores QUEUED. A digest mismatch records FAILED without partial exception writes. Investigate the retained source before restaging.

This implementation intentionally separates capture from consumption for exact cutoff semantics. It supports operator-invoked workers. Automated scheduling, cancellation, failed-job retry, exception resolution and correction approvals remain open. The [drill](queue-run.txt) checks database outbox creation for queue transitions. It does not prove downstream delivery of those new events.
Independent Python review caught invalid worker modes falling through to normal checks. All three new regressions failed before the guard and passed after it. Python re-review and final independent integration review passed, including the rollback and damaged-source drill.

### Assigned exception decisions (V35, FR-45 and NFR-19 in progress)

A tenant observer starts investigation with investigate_exception(tenant, exception, expected_version, analyst, reviewer, command_key). Use distinct active users with the ANALYST and REVIEWER grants scoped to RECONCILIATION. A transaction holds the exception lock through the transition and command receipt. Reuse the key after losing a response. Receipts expire after 168 hours and remain reserved. Changing the requested assignment under a used key conflicts.

Use exception_packet(tenant, exception) under the observer login for the controlled handoff. The assigned analyst posts a Resolution to /api/v1/admin/reconciliation/exceptions/{id}/proposals. The evidence list currently contains exactly the originating integrated run ID. The assigned reviewer checks the proposal and the source digest before posting ApprovalRecord to the approvals sibling route. Both commands require If-Match and Idempotency-Key. The approval SHA-256 covers canonical JSON [tenant, exception, proposed_version, run_id, source_digest, analyst, proposal]. The response omits the private proposal and evidence.

The [integration drill](exception-run.txt) follows an UNKNOWN observation through APPROVED. No funds move. Approval authorizes no automatic retry or refund. Escalation, validation against fresh balanced evidence, compensation and downstream event consumption remain open. SQL observer calls are internal service operations. Reviewer UI and notification delivery remain pending.
Independent review identified missing replay of committed assignments. The corrected drill covers lost responses, same-key reassignment conflicts, stale versions under fresh keys and denial after grant revocation. Python and code re-reviews passed. Final integration review confirmed four audit events without a second posting.

### Provider exception outcomes (V36, FR-45 and NFR-19 in progress)

Use the tenant observer function resolve_exception(tenant, exception, expected_version, action, evidence_run, command_key). To escalate an open, investigating, proposed or approved exception, pass escalate and its original run. This preserves the decision record and moves the exception to UNRESOLVED. Reinvestigation uses a new command key and current version.

For validate_reconciled, first obtain a newly signed complete statement after approval. Set RECONCILE_SETTLEMENT_REF to the exact posting UUID when staging the new integrated source. Use a fresh source reference and enqueue the run as in V34. The trusted CLI verifies the provider signature and includes a single settlement record only if all payment fields match. Omit the settlement variable in worker mode. Use the resulting completed admin run as evidence in a READ COMMITTED transaction. The observer cannot use an old transaction snapshot for closure. Replays require the same key, action, expected version and evidence. Receipts remain reserved after seven days.

Closure checks the original decision digest, posting identity, transfer, currency, amount, current ledger totals and derived balances. The integrated report must have zero errors. Both the provider watermark and the database cutoff must be fresh. Later signed evidence or conflicting statements at the same watermark prevent closure. A tenant advisory lock serializes source registration with validation. The [drill](outcome-run.txt) covers replay, escalation, wrong references, stale and contradictory evidence, stale snapshots, balance drift and settlement without a new posting.

This command handles matched payment settlements. Provider-only exceptions without a local posting and non-provider discrepancies remain open for investigation or escalation. It neither compensates a payment nor rebuilds balances. The trusted staging process retains responsibility for signature verification. Projection checks describe the staged cutoff.
Independent reviews caught a worker ignoring the settlement option, reversed watermark ordering and stale transaction snapshots. Python and SQL re-reviews passed. Independent review of the final two-connection integration log confirmed rejection of superseded evidence and no duplicate posting.

### Rebuilding derived balances (V37, FR-45 and NFR-19 in progress)

A reconciliation that detects balance drift captures a count, validity flag and digest of affected accounts, currencies, posting sequences, ledger amounts and prior snapshot fingerprints. Only an integrated admin run with no other control errors qualifies. The assigned analyst proposes REBUILD_BALANCES with the originating run as evidence. The independent reviewer approves the exact proposal digest through the V35 flow.

As the tenant observer call rebuild_balances(tenant, exception, expected_version, command_key) in READ COMMITTED. Reuse the command key to recover a lost result. The operation locks tenant accounts in identifier order and then snapshots. This sandbox choice pauses concurrent posting for that tenant during recomputation. It rejects superseded runs, changed drift, invalid sequence coverage, unbalanced journals and reused approvals. It accepts no amount parameter. Only derived rows are inserted or updated. Audit and command receipt commit with the repair.

Run another integrated check before considering the incident recovered. The balance exception remains APPROVED pending a separate validated closure. A stale proposal requires new evidence and review. This repair does not compensate payments, repair a ledger gap or change a provider outcome.
The first integration run failed on an ambiguous JSON subtraction operator. Explicit grouping and a text operand fixed it. The [final drill](balance-run.txt) verified missing and corrupt rows, approval drift, rollback and replay. Independent SQL and Python re-reviews passed against the final log.

### Validated balance closure (V38, FR-45 and NFR-19 in progress)

After an approved rebuild, obtain a fresh signed complete statement and stage and process another integrated run. Use resolve_exception with validate_reconciled, the current approved version, that new run ID and a fresh command key. The original evidence cannot close the incident. An approved exception without its own successful rebuild receipt stays open even if someone repairs the same accounts under a different exception.

The check links the audited repair to the approval, source digest and prior drift. Both the new cutoff and statement watermark must follow the repair. The verifier locks accounts and snapshots in order, recomputes drift, confirms ledger counts and checks the five-minute statement window again after validation. A lock wait can exhaust that window. Obtain fresh evidence and use a new key after a terminal conflict.

Run CHECK_CLOSURE_EXPIRY=1 with python -u -X utf8 -m pipeline.stream.core_check to include the wall-clock expiry drill. This intentionally adds about five minutes. The standard run covers the same closure logic without the timed lock wait.
The [two sandbox runs](closure-run.txt) used identical V38 SQL. The first tested real expiry during lock contention. The second added Kafka delivery checks for the three reconciliation topics. It matched 72 distinct events against each of the audit and intelligence-worker inboxes and found no dead letters. Both groups used a shared test viewer principal. This verifies delivery to persisted inboxes only. Consumer business actions and production identity isolation remain outside this drill.
Independent review found that an initially fresh statement could expire during a lock wait. The final check now runs after both validation paths. SQL and Python re-reviews passed against the timed and delivery logs.

## V39 — approved payment compensation (FR-45, NFR-19)

Keep the payment POSTED for history. A separate balanced COMPENSATION journal links back to that posting. The original dispute requires a COMPENSATE proposal and independent approval. For a newly signed FAILED statement with the same payment details, the requesting administrator must also have active COMPENSATION authority and a dedicated login mapped through compensation_operators. Use compensate_payment(tenant, exception, approved_version, confirmation_run, command_key, client_reference) in READ COMMITTED. Supply a UUID reference per operation. Persist this reference across retries and login rotation. An ambiguous provider result cannot authorize a reversal.

Review identified a login-bound receipt, missing recovery across key changes and an unclosable confirmation exception. Recovery now binds the stable operator UUID, tenant and request. An alias key inherits the original seven-day replay deadline. Confirmation requires its own assignment and approval. After event delivery, process another complete signed statement targeting the original posting. Validate the original dispute before its confirmation using the same fresh proof. The second closure checks the exact evidence run and parent audit receipt.

The drill uses a dedicated database login for a fixture administrator who also owns the payer wallet. It tests separation from the analyst and reviewer. Separate customer and staff identities in the operational deployment and consumer-specific credentials remain unverified. The privileged SQL function is the operator interface for this drill. Discrepancy reporting, general recovery and downstream correction remain open.
Independent SQL and Python re-review passed. The reviewer matched six file hashes and all recorded PASS lines against the [V39 run](compensation-run.txt). Both inboxes received 95 reconciliation events. FR-45 and NFR-19 remain in progress.

## V40 — participant exclusion and ownership changes (FR-45, NFR-19)

The sandbox now uses a separate staff principal and login for compensation. Assignments can still include a transaction participant. The Core API denies a proposal or approval by either original party even when assigned and granted the matching role. Escalate such a case and reassign independent staff. The operator cannot use a reassigned login to retrieve another principal's receipt.

Independent review identified a risk of debiting a successor after a change of wallet ownership. Under account locks the compensation check now requires the destination account and owner recorded by the original decision to match the credit entry and current owner. Missing or inconsistent destination evidence blocks execution. This stricter choice prevents applying an old liability to a different customer.

The rejected payer's separate observation remains UNRESOLVED for investigation. The original and confirming disputes have separate approvals. The [sandbox drill](separation-run.txt) checks only the compensation and exception workflow. Other administrative paths, consumer identity isolation and full recovery remain open.
Independent SQL and Python reviews passed after the ownership and escalation fixes. Final independent evidence review matched all six hashes and PASS lines. Both Kafka inboxes received 104 reconciliation events.

## WP03 and WP12 â€” live projection recovery

FR-45 and NFR-19 remain in progress. The [recovery drill](redelivery-run.txt) removes six published financial events, including the entire payer history. It requests two deliveries followed by all six before consumption. The live group must converge to nine distinct expected financial rows with unchanged outbox publication times and no discrepancy. A separate negative case intentionally leaves one missing event quarantined. This is a detected exception awaiting review.

Review found ignored topic filters, possible unapproved quarantine replay and a race with concurrent quarantine insertion. The command rejects unsupported arguments before connecting. A shared tenant transaction lock serializes recovery and quarantine. See the [operator procedure](../../pipeline/stream/README.md#recover-missing-financial-events). Owner-approved DLQ release and broader recovery remain open.
Independent SQL and Python re-review passed. The evidence reviewer verified eight file hashes, Flyway V40 and 25 PASS lines from both integration logs. The 12 unit tests were run separately.

## Financial DLQ redrive â€” FR-45 and NFR-19

A dedicated owner login approves the published envelope against the captured hash. The relay rechecks the grant and sends the canonical outbox event. The original projection worker verifies the inbox before resolving the quarantine. The [integration run](redrive-run.txt) exercised both financial topics and reconciled nine expected financial events after recovery. The earlier missing-event drill remains the historical pre-approval result.

Independent review found that an obsolete grant could strand an undispatched approval and that payment projection fields were insufficiently checked. A fresh grant now requires a new command UUID. Supersession preserves the old record. Payment confirmation rejects non-null movement or posting fields. SQL and Python re-review passed. The [runbook](../../pipeline/stream/README.md#owner-approved-financial-redrive) documents remaining limitations including committed dispatch without subsequent consumption. Broader incident recovery and release gates remain open.
The independent reviewer matched eight file hashes, Flyway validation and 28 PASS lines against both integration logs. The 17 pytest cases ran separately.

## Missing inbox after dispatch â€” FR-45 and NFR-19

The [offset drill](offset-run.txt) commits Kafka offsets without storing two copies locally, then obtains a new owner approval linked to the prior dispatch. The old approval cannot dispatch or confirm. The new one remains idempotent. A present inbox blocks another approval. Independent review caught insufficient partition error checking. The revised drill verifies each commit and reads the stored next offset with a fresh consumer before consuming. SQL, Python and evidence re-review passed with five hashes and 28 integration PASS lines verified. Offset loss and owner rotation were tested separately. See the [procedure](../../pipeline/stream/README.md#missing-inbox-after-committed-dispatch).

## Compensation operator key (V42)

The clean-install invariant check found that the V39 operator primary key started with login. V42 installs a unique login index before replacing the primary key with (tenant_id, login). The index preserves exclusive assignment of a database login across tenants, including concurrent provisioning. Existing tenant and user references and authorization checks remain unchanged. [Database regression evidence](../WP10/notifications-run.txt) covers clean install, upgrade and restore. The V42 drill does not repeat the full compensation exercise.
The [V42 Kafka regression](v42-stream-run.txt) subsequently exercised compensation, participant separation, recovery and replay ACLs with notifications.requested.v1 included in the live topics. It does not prove downstream delivery of notifications.status.v1.
