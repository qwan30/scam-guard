# WP06 evidence processing

The local processor accepts synthetic text, JPEG and PNG. The caller supplies the tenant and consent after authorization. SQLite stores withdrawals and serializes worker publication against cancellation. A withdrawal hides derived text and removes the corresponding local files. Each upload has its own quarantine object so deleting one copy leaves another consent scope intact.

Run python -m pytest pipeline/evidence -q. Tests reproduced disclosure of text after withdrawal and image publication after cancellation, then passed with a revision check in the write transaction. The JPEG regression also exposed an unsupported animation property. The suite checks actual EXIF and ICC removal.

Core authorization, scoped upload URLs, durable recovery, deletion receipts, OCR, QR, redaction, worker event publication, model comparison and Gate C evaluation remain open. Image results remain uncertain until extraction is available.

Independent review found that one locked file prevented deletion of later items. Cleanup now attempts every artifact, reports pending items and supports retry by calling revoke_consent again after restart. The reviewer verified the locked-file scenario and approved the fix. All six evidence tests passed. Automated retry remains open.

## V19 image worker

Run the [isolated decoder build](../../pipeline/evidence/isolated/README.md) first. Run tests/evidence/run_worker.py with the packaged wallet and PostgreSQL sandbox. This covers the image path of FR-06, FR-07 and NFR-03.

For a long-running worker use python -m pipeline.evidence.worker. Provision one PostgreSQL login per tenant named sg_evidence_<canonical tenant UUID> with membership in sentinel_evidence only. Set EVIDENCE_DSN, EVIDENCE_TENANT, the wallet's WALLET_OBJECT_ROOT, an independent base64 EVIDENCE_ENTITY_KEY of at least 32 random bytes and EVIDENCE_DECODER_ID to the locally verified sha256 image ID. Use filesystem permissions to restrict each worker to the tenant directory. Only synthetic fixtures have been tested. The host process needs Docker access. The untrusted decoder receives bytes through stdin without mounts, network or DB credentials.

Polling the indexed evidence state avoids dependence on event delivery. Each claim has a 60-second lease and at most three attempts. Expired jobs transition through FAILED before retry. The worker rechecks authority before scan completion and publication. The READY transaction writes one revision and one ready event. No OCR text or raw QR goes into the result. Results retain code, image coordinates, OCR confidence, tenant HMAC and local reputation. Unknown QR contents cannot confirm a payment. The 0.8 uncertainty threshold is an uncalibrated extraction heuristic. Image integrity checks and sandbox decoding provide no antivirus verdict.

Review identified tenant switching through a session variable, job starvation on lock timeout, unbounded subprocess output and loss of a flagged QR after sixteen links. The fixes bind tenant selection to the database login, handle lock errors per item, cap output and prioritize flagged results with uncertainty on truncation. Independent code re-review passed these fixes. The local rule extractor still needs model comparison, OCR quality evaluation, formal model and data governance, binding, cancellation and deletion integration.

The [V19 recovery run](worker-run.txt) exercised a locked first job, an unrelated second job, a foreign tenant with active evidence and termination of the polling database session. Independent review confirmed the new upload reached READY after reconnect.

## G10 advisory checks on V50

FR-06 and WF-01 remain in progress. The [TLS run](check-run.txt) exercises owner-only asynchronous text, image and mixed checks. Create a login named sg_check_<canonical tenant UUID> with only sentinel_check membership. Supply CHECK_TENANT and CHECK_DSN through the local secret environment. Run python -m pipeline.evidence.checks for periodic expiry and processing, or add --once for one cycle. Keep the separate V19 decoder running for uploads. A 30-second claim expires after a crash. Three unsuccessful claims end in FAILED. Cancellation uses the latest version. A revoked grant or invalid source removes access to advice. Results expire within 24 hours or earlier at source expiry.

Core extracts bounded Vietnamese indicators before enqueueing and fingerprints the input with a keyed hash for retry. This limits retention of sensitive text. The worker returns one advisory reason under a deterministic priority order. Unknown or ambiguous inputs require independent verification. No check approves a transfer. Image inputs in this run use TLS uploads and synthetic V19 OCR results. Classifier calibration, source highlighting, end-to-end binding, deletion across stores, upgrade, restore and broker replay on V50 remain open.

Independent code and Python reviewers passed the API, SQL and worker scope after lease replay and cancellation coverage, including stale completion, token reuse, exhaustion and withdrawal. No Gate C or E sign-off.

### V50 replay follow-up

The [V50 browser and migration checks](../WP10/check-run.txt) now include clean PostgreSQL, upgrade with a V1 fixture and restoration. The [Kafka run](check-kafka.txt) delivered 33 events on eight topics including 20 Scam Check events. Payloads contained only the job reference and status. Three ready jobs expired on withdrawal. One job exhausted its leases, one was cancelled during processing and one expired before a claim. Independent Python and code review passed the new assertions. The live projection and two isolated replays matched full outbox envelopes with an empty DLQ and unchanged checks and postings. Sorting by aggregate version checks completeness, not broker arrival order. This local single-broker exercise provides no throughput or availability claim.

### V52 · Owner-selected image attachment

The [Protect integration record](../WP10/progress.md#wf-01--optional-checked-image-on-a-transfer) and [run](../WP10/link-run.txt) cover FR-38 candidate attachment using a READY check, withdrawal, fresh decisions and cancellation. The check deadline gates attachment. Consent, evidence validity and transfer controls remain authoritative. The image alone supplies no verified risk signal. Gate B and C acceptance remains open.
