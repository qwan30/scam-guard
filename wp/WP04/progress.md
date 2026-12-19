# WP04 payee verification progress

The sandbox implementation is on the `codex/sandbox` candidate. V11 adds a tenant-scoped mock directory, owner epoch checks, consent and validity fences, and a stored verification result. The authenticated API exposes POST and GET recipient verification routes and validates `VerifyRecipient` using the generated OpenAPI schema.

The live run on 2026-12-16 used a fresh PostgreSQL 16.13 container and the packaged Java service. It passed Unicode normalization, MATCH, CLOSE_MATCH, NO_MATCH, UNAVAILABLE, idempotent replay, stale `If-Match`, expiry, owner epoch changes, consent withdrawal, and cross-tenant read checks. Maven reported 31 tests and BUILD SUCCESS before the runner. OpenAPI regeneration reported 95 operations and PASS.

The Docker rerun succeeded on PostgreSQL 16.13 with Flyway V12 and the rebuilt JAR recorded in [WP08](../WP08/progress.md). Independent acceptance of the complete workflow remains open. Upload processing, evidence deletion, OCR, and fault recovery remain open under WP04.

The mock directory is synthetic and local. No external identity provider or real recipient directory is connected.

## V17 purpose-specific consent

POST /consents grants PAYEE_CHECK or EVIDENCE_CHECK under sandbox policy version 1. GET /consents/{id} returns the owner's receipt. POST /consents/{id}/withdraw advances the consent version and authority epoch. These commands now bind to the HTTP adapter. The live OpenAPI catalogue has 101 operations. Audit records become eligible for nonfinancial purge after 90 days. No elapsed-time purge was tested.

The payee runner previously failed with 404 when granting through HTTP. It now checks same-tenant peers, other tenants, wrong purpose, concurrent grants, stale ETag, withdrawal, replay and replacement without reactivating previous results. Independent testing of six competing grants produced one creation. Six same-key withdrawals produced one write. Independent re-review approved the revised audit retention and adapter inventory.

JAR SHA-256 D63F8EDF7611DCE0216EF1A9DCC2C33C75ADD229B57CE0C900E2AAAEF67D0E27 passed the payee suite against PostgreSQL 16.13 with 17 validated migrations. Withdrawal immediately blocks further payee use. The consent command alone does not establish cross-store deletion or evidence-processing acceptance.
