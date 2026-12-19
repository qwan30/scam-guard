# WP04 payee verification progress

The sandbox implementation is on the `codex/sandbox` candidate. V11 adds a tenant-scoped mock directory, owner epoch checks, consent and validity fences, and a stored verification result. The authenticated API exposes POST and GET recipient verification routes and validates `VerifyRecipient` using the generated OpenAPI schema.

The live run on 2026-12-16 used a fresh PostgreSQL 16.13 container and the packaged Java service. It passed Unicode normalization, MATCH, CLOSE_MATCH, NO_MATCH, UNAVAILABLE, idempotent replay, stale `If-Match`, expiry, owner epoch changes, consent withdrawal, and cross-tenant read checks. Maven reported 31 tests and BUILD SUCCESS before the runner. OpenAPI regeneration reported 95 operations and PASS.

The Docker rerun succeeded on PostgreSQL 16.13 with Flyway V12 and the rebuilt JAR recorded in [WP08](../WP08/progress.md). Independent acceptance of the complete workflow remains open. Upload processing, evidence deletion, OCR, and fault recovery remain open under WP04.

The mock directory is synthetic and local. No external identity provider or real recipient directory is connected.
