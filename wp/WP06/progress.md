# WP06 evidence processing

The local processor accepts synthetic text, JPEG and PNG. The caller supplies the tenant and consent after authorization. SQLite stores withdrawals and serializes worker publication against cancellation. A withdrawal hides derived text and removes the corresponding local files. Each upload has its own quarantine object so deleting one copy leaves another consent scope intact.

Run python -m pytest pipeline/evidence -q. Tests reproduced disclosure of text after withdrawal and image publication after cancellation, then passed with a revision check in the write transaction. The JPEG regression also exposed an unsupported animation property. The suite checks actual EXIF and ICC removal.

Core authorization, scoped upload URLs, durable recovery, deletion receipts, OCR, QR, redaction, worker event publication, model comparison and Gate C evaluation remain open. Image results remain uncertain until extraction is available.

Independent review found that one locked file prevented deletion of later items. Cleanup now attempts every artifact, reports pending items and supports retry by calling revoke_consent again after restart. The reviewer verified the locked-file scenario and approved the fix. All six evidence tests passed. Automated retry remains open.
