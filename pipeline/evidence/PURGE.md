# Image purge and recovery

Use a separate private filesystem for the deletion journal outside the wallet object tree and its snapshots. Restrict both to the assigned service accounts. Protect the journal key separately from backups. In this sandbox the host administrator controls these paths. Never permit untrusted local writers or remount a different store while the worker runs.

For each tenant create a PostgreSQL login named sg_purge_<canonical UUID> whose only application role is sentinel_purge. Configure PURGE_DSN, EVIDENCE_TENANT, WALLET_OBJECT_ROOT, PURGE_JOURNAL_ROOT and PURGE_JOURNAL_KEY. The last value is a distinct base64-encoded random key of at least 32 bytes.

On initial provisioning, create both private roots. Put a file named .store-id directly below WALLET_OBJECT_ROOT/<tenant UUID> containing exactly that UUID in ASCII without a newline. Initialize the separate journal once from the repository root.

    python -c "import base64,os; from pipeline.evidence.purge import Archive; Archive(os.environ['PURGE_JOURNAL_ROOT'],os.environ['EVIDENCE_TENANT'],base64.b64decode(os.environ['PURGE_JOURNAL_KEY'],validate=True)).provision()"

Run python -m pipeline.evidence.purge. The worker polls every five seconds, with at most 32 jobs per batch. If a mount or key is unavailable, restore the existing store and retry. Never initialize a replacement journal during recovery. A missing or conflicting tombstone must be investigated before restoring a snapshot. Keep the journal independently of the snapshot for at least the full backup window plus verification.

Check owner receipts and internal impacts. PARTIAL requires retry and BLOCKED requires resolution of coverage or retention exceptions. Verify the oldest eligible request against the 24-hour target. The worker handles the revision-one image directory and the local OCR result only. It does not attest to backup expiry. COMPLETED_ONLINE still carries BACKUP_PENDING. The 7-day horizon is an earliest eligible time. Windows file flushes do not prove durability of directory metadata after power loss. No automated restore authorization follows from these checks.
