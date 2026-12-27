# WP04 payee verification progress

The sandbox implementation is on the `codex/sandbox` candidate. V11 adds a tenant-scoped mock directory, owner epoch checks, consent and validity fences, and a stored verification result. The authenticated API exposes POST and GET recipient verification routes and validates `VerifyRecipient` using the generated OpenAPI schema.

The live run on 2026-12-16 used a fresh PostgreSQL 16.13 container and the packaged Java service. It passed Unicode normalization, MATCH, CLOSE_MATCH, NO_MATCH, UNAVAILABLE, idempotent replay, stale `If-Match`, expiry, owner epoch changes, consent withdrawal, and cross-tenant read checks. Maven reported 31 tests and BUILD SUCCESS before the runner. OpenAPI regeneration reported 95 operations and PASS.

The Docker rerun succeeded on PostgreSQL 16.13 with Flyway V12 and the rebuilt JAR recorded in [WP08](../WP08/progress.md). Independent acceptance of the complete workflow remains open. Upload processing, evidence deletion, OCR, and fault recovery remain open under WP04.

The mock directory is synthetic and local. No external identity provider or real recipient directory is connected.

## V17 purpose-specific consent

POST /consents grants PAYEE_CHECK or EVIDENCE_CHECK under sandbox policy version 1. GET /consents/{id} returns the owner's receipt. POST /consents/{id}/withdraw advances the consent version and authority epoch. These commands now bind to the HTTP adapter. The live OpenAPI catalogue has 101 operations. Audit records become eligible for nonfinancial purge after 90 days. No elapsed-time purge was tested.

The payee runner previously failed with 404 when granting through HTTP. It now checks same-tenant peers, other tenants, wrong purpose, concurrent grants, stale ETag, withdrawal, replay and replacement without reactivating previous results. Independent testing of six competing grants produced one creation. Six same-key withdrawals produced one write. Independent re-review approved the revised audit retention and adapter inventory.

JAR SHA-256 D63F8EDF7611DCE0216EF1A9DCC2C33C75ADD229B57CE0C900E2AAAEF67D0E27 passed the payee suite against PostgreSQL 16.13 with 17 validated migrations. Withdrawal immediately blocks further payee use. The consent command alone does not establish cross-store deletion or evidence-processing acceptance.

## V18 signed image intake

Run tests/evidence/run_upload.py from the repository root with the packaged wallet. Configure WALLET_UPLOAD_ORIGIN to the HTTPS origin without a path and WALLET_OBJECT_ROOT to a private absolute directory outside the web root. The integration harness uses a disposable certificate and validates it. Exclude signed PUT paths from proxy access logs. Only the sandbox service and its worker should have filesystem access.

The owner receives a five-minute capability for a declared PNG or JPEG up to 10,000,000 bytes. SQL locks consent and evidence at publication. A random object generation below tenant/EVIDENCE_CHECK/id/1 isolates rollback cleanup from competing attempts. Replay regenerates the original signature after authorization without storing it in wallet_results. PUT remains single use. Completion checks stored bytes against the declared digest and emits evidence.submitted.v1 once.

The original wallet returned 404 on initiation. Independent review reproduced 202 on changed input after a terminal completion error. The fix records terminal errors and rechecks access on replay. Review also found a rollback race and premature rejection of initiation retries after PUT. Generation isolation and a separate replay check address these.

This covers intake for FR-06 and NFR-03. The seven-day retention timestamp does not establish deletion. Process death during staging or commit still requires orphan reconciliation. Image decoding, malware isolation, bindings, deletion receipts and downstream processing need separate integrated evidence.

A forced deferred PostgreSQL failure left a file after the first rollback implementation. The revised handler locks the owner row in a fresh transaction and discards only the unpublished generation. The [V18 run](upload-run.txt) passed the forced rollback and subsequent competing PUTs. Independent Python review passed after tightening tamper, expiry and withdrawal assertions. Independent Java and SQL review passed the replay changes and final reconciliation against the HTTPS run. This verdict covers intake only.

## V20 owner receipts and access revocation

DELETE /evidence/{id} binds method, resource, key and If-Match to one request. GET /deletion-requests/{id} checks tenant and owner independently of continued access to the source. Withdrawal and direct deletion share an atomic fence, including the authority epoch, lease revocation, journal, audit and outbox. Unknown downstream dependencies force review. This implements the logical portion of FR-09 and NFR-21 under K6. K7 retains both the HTTP and scheduled internal entry points.

Independent code review passed the owner and lease checks. The [TLS run](deletion-run.txt) also paused PUT after eight bytes until DELETE committed. The server refused publication and removed the staged file. Staging now reserves a file inside the revision directory under the evidence lock so an interrupted upload can be located. Physical purge and backup verification need their own evidence.

## V21 online purge for FR-09 and NFR-21

The [purge worker](../../pipeline/evidence/PURGE.md) removes revision-one image generations and staged files, erases the database result and clears the content digest and path. It preserves an authenticated minimal journal outside the snapshot. Per-source locks avoid holding a global payment dependency lock across filesystem work. Only the tenant purge login may advance the transaction. An expired source enters the same deletion flow. Unresolved lineage or retention holds prevent completion.

Independent review found that a missing journal volume could be mistaken for a new store and that stale database writes could reverse deletion. The worker now requires preprovisioned journal identity. PostgreSQL rejects late OCR results and changes to a purged tombstone. Independent review passed the corrected code and [live test](purge-run.txt). The run separately simulated a missing journal and a missing object store, verified retry, checked tenant isolation and confirmed backup status stayed pending. It did not measure the 24-hour target or demonstrate physical backup expiry.

## V23–V25 · FR-38 candidate lifecycle

The wallet accepts an owner's READY revision with live EVIDENCE_CHECK consent. The sorted evidence references enter the intent hash. Changing membership invalidates stale decisions, controls and grants. A held transfer retains its deadline and needs a new HOLD decision. The candidate alone supplies no risk signal. Source deletion detaches shared references, while expiry removes only the due bindings. Posting checks validity independently of worker timing.

Independent review identified a lost evaluation after a committed transition and unrelated deletions blocked by expiry contention. Recovery reuses the locked intent version to fence competing completions. The purge worker handles expiry in a separate transaction and reports retryable failures. The [run record](binding-run.txt) covers the scoped checks. Context matching, verification, conflicts and evaluation on the integrated policy remain open. Gate B and C remain open.

## V26–V27 · FR-38 payment context

[Integration checks](context-run.txt) use synthetic OCR tokens and VietQR payloads passed into the same field parser as the image worker. The separate decoder drill uses an image fixture. Sandbox identifiers are limited to BANK01 and 970436 for OCR and 970436 for the supported VietQR format. The worker preserves leading zeros in tenant and institution scoped account HMACs. Use the same secret at directory provisioning. OCR accepts SG:institution:account with optional :amount:VND in one token at confidence at least 0.9. QR validates bounded ASCII TLV and checksum for account transfers only. Missing, malformed and unsupported inputs cannot verify a relationship.

Use current_binding_context under the wallet identity for live status. The stored relationship records historical assessment. Verification requires the owner request plus an exact current mock directory result for this intent, both consent scopes, destination, owner epoch, time and any stated amount. It makes no claim of image authenticity or fraud. Independent review found leaked institution values, stale directory matches, lost retry after an outage and expired conflicts affecting live results. The allowlist, directory generation, renewed attestation and live conflict tests passed re-review. The WP02 policy still uses fixture signals. Integrated model and UI use and Gate B/C evidence remain open.

### V52 · Owner-selected image attachment

The [Protect integration record](../WP10/progress.md#wf-01--optional-checked-image-on-a-transfer) and [run](../WP10/link-run.txt) cover FR-38 candidate attachment using a READY check, withdrawal, fresh decisions and cancellation. The check deadline gates attachment. Consent, evidence validity and transfer controls remain authoritative. The image alone supplies no verified risk signal. Gate B and C acceptance remains open.

### V53 · Recipient verification and consent

[Source hashes and run](payee-v53-run.txt) cover FR-37 and the recipient check used by WF-01 and WF-07. V52 returned “AssertionError: 200” after a directory change and restoration. V53 checks the captured generation, active grant, payer, original intent binding and current recipient epoch. The result was “PASS directory change and restoration cannot resurrect old payee results”. Independent review found an owner change could leave a matching directory entry usable for the prior intent and identified a lock inversion. The corrected path locks tenant and consent authority before the intent. Tests returned “PASS matching directory and new authority owner never validate the previous intent”. Rejected versions are terminal for that operation key.

Grant lookup is scoped to the authenticated owner and purpose. Cancellation and withdrawal are serialized with grant creation and protected by version checks. No name or consent ID enters the verification event. Independent Core and Python re-reviews passed, including the [Kafka comparison](../WP03/progress.md#fr-37--recipient-event-replay). The directory is synthetic. Integrated risk use and external coverage remain open.
