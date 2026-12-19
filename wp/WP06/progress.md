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
