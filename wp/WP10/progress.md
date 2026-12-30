# WP10 · Protect sandbox

First build and verify the [isolated image reader](../../pipeline/evidence/isolated/README.md). The demo checks the installed decoder against the recorded inventory. Run from the repository root with Python 3.12, the root dependencies, Java 21, Maven, Docker and Chrome. Use the project virtual environment.

```text
mvn -B -ntp -f services/core/pom.xml clean package
mvn -B -ntp -f tests/db/pom.xml org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy-dependencies
uv pip install -r services/protect/requirements-test.txt
docker image inspect scamguard-decoder:v1 --format='{{.Id}}'
python tests/wallet/demo_protect.py
```

Use the one-time link in a private browser window on the same machine. Keep the terminal open. Enter `proof` in the terminal only when the synthetic step-up challenge appears and enter the returned code within one minute. Use `quit` to stop and dispose of the fixture. The database proof issuer belongs only to the test harness. The [gateway](../../services/protect/server.py) has no database credentials.

## Scope and checks

The first wallet and eight recipients are the synthetic fixtures in tests/wallet/seed.sql. Display aliases identify fixtures only. The default journey requires no uploads. The page uses native HTML and JavaScript to keep the local runtime independent of an external build or asset service. Core supplies allowed actions, authoritative state and receipts. The gateway keeps the bearer token, nonce, completion IDs, transfer commands and idempotency keys off the page. A single user and active transfer are held in process memory. Reload works only while the gateway and session remain alive. Run on an isolated trusted development machine because HTTP cookies on loopback are shared across ports. Do not use real data.

Run `python tests/wallet/run_protect.py` for the [Chrome integration drill](browser-run.txt) and `python -m pytest -q services/protect/test_server.py` for stored creation-error recovery. The browser test covers FR-04 and parts of WF-02 and NFR-12 at 375 × 812. It uses a disposable Core and PostgreSQL, an external synthetic proof and a deliberate K4 write failure. It verifies four posted payments across eight intents and observes a lost confirmation response after Core posts. It checks that double-clicking a warning does not post and that reevaluation keeps its command through a 30-second lease.

Review found an accidental double-click confirmation, stale step-up wording, missing independent verification guidance, discarded reevaluation keys and repeated creation errors. The UI delays enabling confirmation for 650 ms and ignores repeated clicks and held keys. The gateway looks up returned operation references and retains keys while evaluation is pending. The two stored-error cases use mocked HTTP responses.

Remaining work includes persistent identity and history, integration with verified recipient data, voluntary evidence, Scam Check, review requests, appeals, reports, deletion, notifications, full keyboard and screen reader checks and consented usability evaluation. This drill does not close WP10 or any release gate.
Independent gateway, Python and JavaScript re-reviews passed. Evidence review matched eight file hashes, five browser PASS lines and Flyway V40. The two mocked creation-error tests ran separately.

## Held transfer follow-up (FR-36, FR-41)

[Chrome and Core drill](../WP10/review-run.txt) uses separate assigned analyst and reviewer sessions via the case API. The payer refreshes and reloads after denial or release. Release still requires explicit confirmation. The gateway remembers a previously observed hold only for explanatory text during the active session. Core controls every available action. Staff roles are provisioned by the fixture. Reports, appeals and notifications remain open.
Independent Python, JavaScript and integration reviews passed for this drill. Evidence review matched 11 hashes and seven PASS lines. Two gateway unit tests also passed separately.

## Payment inbox (FR-40, G20, V41)

The [notification drill](notifications-run.txt) runs against an isolated PostgreSQL database. Run the build above, then run `python tests/wallet/run_notifications.py` and `python tests/wallet/run_protect.py`. The latter checks in-app reads before delivery. The demo has no background dispatcher.

Payment transitions to HELD, ALLOW_READY, POSTED, DENIED, EXPIRED and CANCELLED enqueue in the payment transaction. The owner can read pending and failed notifications. Acknowledgment changes the version and timestamp independently of delivery. A signed cursor scopes each page to the consumer and tenant. The UI maps allowlisted template keys to fixed Vietnamese copy. It does not render evidence or external links.

For a sandbox worker provision a dedicated login named `sg_notify_<tenant UUID>` with only membership in `sentinel_notification`. Supply its PostgreSQL connection string through `NOTIFICATION_DSN` and run `python -m pipeline.notifications --tenant <tenant UUID> --batch 100` for each batch. A nonzero exit means the invocation failed. An exit of zero reports processed rows including recorded delivery failures. Inspect delivery status and attempt count in the tenant's operational database. Run subsequent batches for remaining and due retries.

The sandbox uses a local in-app receipt so delivery, audit and outbox writes commit together. Workers skip locked rows. A failed delivery retries after 30 then 60 seconds with a maximum of three attempts and a 24-hour deadline. These are sandbox choices to bound retry traffic. The first drill used single batches. External delivery and incident and appeal templates remain open.

Review found malformed notification IDs could disconnect the gateway and late inbox responses could interrupt amount entry. Validation now rejects invalid IDs before Core access. The live region announces results without moving focus. Independent Python and JavaScript re-reviews passed, as did review of the Java, SQL and worker integration.

The final regression uses V42. The browser fixture reuses one eligible reviewer distinct from the analyst so workload routing cannot assign the second proposal to a different reviewer. The gateway consumes the size-limited request body before rejecting a missing origin to avoid a socket reset observed on Windows. The wallet SQL regression checks the exact event counts for posting, both account updates and notification enqueue.
Independent V42 evidence review matched 17 SHA-256 hashes and 20 log lines. The gateway tests passed separately (eight cases).

## Scheduled delivery and Kafka verification

With the same tenant-specific credentials, run `python -m pipeline.notifications --tenant <tenant UUID> --batch 100 --interval 5`. The first batch starts immediately. The worker waits five seconds after each batch finishes. Choose 1 to 3600 seconds and optionally set `--cycles N` for a bounded job. Omitting the interval preserves single-batch operation. A failed database invocation exits nonzero for supervision. The scheduler does not install itself or start with the browser demo.

Each batch uses a new connection. SIGINT or SIGTERM requests shutdown after active work. Idle waits check at most every 250 ms because Windows delayed signal handling during long sleeps. The [Kafka drill](schedule-run.txt) compares all five serialized notification events against both live and replay inboxes after normalizing UTC timestamps. It verifies acknowledgment before dispatch, two local receipts and no additional delivery on replay. The replay consumer stores events only. The owner reads the authoritative state from Core.
Both independent reviews passed after correcting Windows shutdown latency and expanding envelope comparison to include all metadata.

## Incident support (V43, G18, WF-08, FR-36, FR-40)

The [V43 drill](../WP10/incident-run.txt) exercises incident submission for multiple owned posted transfers, one receipt for concurrent retries, role revocation and a signed owner-specific timeline cursor. The browser submits the active payment and supports later lookup by incident ID. The in-memory gateway keeps a pending request until recovery and requires the matching receipt on a new transfer. The receipt ID must be saved before ending the disposable session.

Analysts use the guarded database command incident_act for triage, investigation, action requests and outcomes. A tenant login named sg_incident_<tenant UUID> with sentinel_incident membership performs close and reopen through incident_service. History, audit, outbox and pending in-app notifications advance together. Each open revision sets a simulated 24-hour next-update target. There is no automated escalation yet. Only INCONCLUSIVE is supported because payment evidence alone cannot establish fraud or verified loss. Evidence supplements, verified determinations, appeals, staff UI, cross-session recovery and user evaluation remain open.

Independent review found that account reassignment could let an original recipient triage their own complaint. The guard now checks the recorded decision dependency as well as current ownership. Review also reproduced loss of the incident reference after an interrupted response. Browser and gateway checks now preserve the reference, reject stale tabs and refuse to combine timeline pages from different revisions. Java/SQL, Python and JavaScript re-reviews passed.

## Independent appeal (V44, G18, WF-08, FR-09, FR-36, FR-40)

The [V44 regression](../WP10/appeal-run.txt) uses an owner, an independent reviewer, other staff and a tenant delivery login. The consumer can contest a denied transfer or a specific incident outcome. Closing the incident preserves the outcome revision. The existing Reason field carries INCIDENT_OUTCOME_<revision> so delayed submissions cannot attach to a newer determination. The owner can look up an appeal by ID. The gateway keeps receipts in memory for the session.

A reviewer claims a submission through appeal_act, begins review via POST /appeals/{id}/reviews, and records uphold, overturn or inconclusive through appeal_act with a reason and the linked decision or outcome. The evidence link establishes what was reviewed. The sandbox does not independently verify the merits of the judgment. Notification delivery records NOTIFIED only after the tenant worker writes its receipt. A successful appeal does not post, refund, reopen or authorize a transfer. Any new transfer requires a fresh decision.

Review found duplicate receipt display after closure and a risk of stranding an appeal when reopening the underlying incident. The UI keys by outcome revision. Reopening locks the incident at READ COMMITTED and refuses while an appeal is submitted, assigned or under review. The earlier V43 limitation on appeals is superseded for these paths. Staff workbench, escalations, supplemental evidence and durable customer sessions remain open. The linked requirements remain IN_PROGRESS.
Independent Java/SQL, Python and JavaScript re-reviews passed. Final review matched the embedded V44 migration, 21 hashes and 28 recorded result lines. All 21 gateway unit tests passed separately.

## Supplemental evidence (V45, G16, WF-08, FR-40)

[Integration record](../WP10/request-run.txt). An assigned analyst requests EVIDENCE_CHECK against an active HELD membership with the current case ETag. For multiple matching intents the earliest deadline wins, with ID as tie breaker. One OPEN request per case and owner prevents overlapping solicitations. No case, SLA, hold or payment update accompanies the request.

The owner's EVIDENCE_REQUEST_OPEN inbox ID doubles as request ID so the existing API can address the initial request version 1 independently of the notification ETag. A response links the latest READY revisions under one live consent. Separate revision references allow purge to remove links. Only the current assigned analyst can read those references through evidence_request_refs. Withdrawal blocks access and response replay. Owners can decline. Analysts cancel via evidence_request_act. There is no new public cancel endpoint.

Run python -m pipeline.notifications --expire-requests --tenant <uuid> --batch 100 --interval 5 with REQUEST_DSN for a dedicated sg_request_<uuid> login in sentinel_request. The deadline applies even between sweeps. A completed decline can replay after the deadline. The worker uses a transaction per batch and skips locked rows. Schedule notification dispatch separately.

The integration uses real TLS Core, storage and database transitions with synthetic scan and extraction results. The customer attachment UI, deadline display, non-hold case types, staff workbench and release evidence remain open. FR-40 stays IN_PROGRESS.

## Owner attachment and consent recovery (FR-40, G16, WF-08)

[Chrome integration](attachment-run.txt) runs with python tests/wallet/run_protect_request.py on a disposable TLS Core, a tenant worker and isolated decoder images. The owner opens a notice, checks its deadline, picks one synthetic PNG or JPEG up to 10 MB and opts into processing. A separate confirmation sends the READY reference. The test checks actual OCR and QR output before completing the journey. External withdrawal leaves decline available. No review or money movement is triggered.

Two authenticated internal Core routes support this loopback gateway. GET /internal/protect/evidence-requests/{id} reads the owner-filtered V45 view. POST /internal/protect/cancel-evidence-grant accepts the original grant key when the browser cannot determine whether consent was granted. It serializes on the grant claim and either fences a late grant with a stored conflict or withdraws an existing active grant. Gate A public schemas are unchanged. The gateway pins PUT to the configured HTTPS Core and evidence ID, refuses redirects and keeps the token and capability server-side. PROTECT_CA supplies a local CA file when required.

Independent review found that retrying a grant during withdrawal could create permission and that an external revocation could hide decline. The corrected implementation reconciles consent and scopes send retries to the attachment. Java, Python and JS reviewers passed the respective changes. The Chrome test uses a real worker drained by the harness. The interactive demo starts a TLS wallet only, without an analyst or OCR worker. State for unsent attachments and withdrawal controls lasts for the gateway session. Multiple attachments per response, durable session recovery, comprehensive accessibility and user studies remain open.

## Suspicious interaction and transfer reports (V46–47, G12, FR-08, FR-21)

[Report checks](../WP10/report-run.txt) cover owner receipts and status, assignment, reviewer separation and terminal revocation. Core accepts a saved recipient or owned transfer. Only three bounded reasons are accepted. For this sandbox the same reporter, subject and reason identify a report. Matching evidence revisions deduplicate across keys. A changed set conflicts. Five new reports per rolling hour is a local quota with a conservative one-hour retry hint. Each new report opens an independent priority-2 case with a 24-hour deadline. These settings have not been calibrated on production data.

In Protect, choose Báo cáo dấu hiệu lừa đảo. Keep the receipt ID for lookup across gateway sessions. API clients can also include evidence IDs with live consent. The V47 browser test submitted without attachments. [Attached report checks](../WP10/report-image-run.txt) cover the later Protect form. The assigned analyst lists the linked report and triages through report_act. Verification requires a different reviewer who cites the same current source revision and records corroboration. The test exercises authorization and provenance using synthetic processing results. It does not establish the factual accuracy of a reviewer judgment.

A report by itself does not label fraud, issue a tag, freeze an account or refund a payment. Revocation invalidates dependent tags and advances authority epochs. The test inserts a verified tag as a fixture. See [WP08](../WP08/progress.md#verified-report-tags) for tag issuance and expiry. Analyst workbench and user evaluation remain open. The transaction caller must roll back and retry SQLSTATE 40001 after dependency drift.

Independent review identified lock inversion, a partition assertion hardcoded to the aggregate ID and retry guidance for definitive conflicts. The revised flow claims the idempotency key first, locks authority resources before cases and tags, checks the dependency set again, derives Kafka keys from topics.json and clears rejected retries.

## Report image recovery

Protect accepts one optional synthetic PNG or JPEG up to 10 MB with explicit consent over a TLS connection to Core. Changing the file, subject or reason resets consent. The gateway checks the file digest on retry and waits for READY before linking evidence. The browser polls up to 30 times at two-second intervals. Choose Thử gửi lại after a reload within the same gateway session. Pending state is in memory for disposable gateways. Configured recovery is described below. The test harness drives the isolated decoder. A running evidence worker is needed for interactive submissions.

Independent review found that two lost requests could leave the retry button pointing to a report without the intended image. The corrected button tracks the latest pending selection and preserves completed receipts. Chrome dropped both requests before delivery and verified that retry required the file before any report could be created.

JavaScript, Python and integrated re-review passed after fixing retry intent and expired uploads. Definitive expiry clears the pending draft before submission. An uncertain response preserves the retry key. The unit suite simulated expiry at upload initialization. HTTP 410 during object PUT was reviewed statically.

## Protect gateway restart

The single-user launcher requires PROTECT_CORE, PROTECT_TOKEN, PROTECT_STATE_PATH and PROTECT_STATE_KEY. Set PROTECT_CA to the trusted CA file for local TLS. Provision a private local SQLite path per session and a separate random 32-byte key encoded as standard Base64 through the sandbox secret store. Never put the token or key in the command line. Start with `python -m services.protect.server` on the operator's trusted loopback machine. Open the printed one-time bootstrap URL privately. Treat it as sensitive.

After a gateway restart use the same file, key, Core URL and still-valid token and open the new bootstrap URL. Previous browser cookies are invalid. The gateway records pending commands before Core writes and saves results before responding. A lost create response reuses the original reference and key. A completed transfer is read back from Core. Opening the wallet never resends confirmation. The checkpoint includes command nonces and may include a pending sandbox proof reference. It excludes the bearer token, cookie and image bytes. AES-GCM binds the checkpoint to the Core URL and exact token. SQLite uses exclusive locking and full synchronization to prevent competing writers.

If recovery fails, keep the file and inspect Core status before starting another transfer. Missing files create new sessions. Do not restore an older file over a live session. Local file deletion, rollback and token rotation require separate reconciliation. Destroy the local file and session key at sandbox teardown. Disposable test gateways can omit persistence. The interactive demo uses a temporary encrypted recovery database.

[Recovery checks](restart-run.txt) exercise a recreated gateway against a continuously running Core and database. They cover lost create and confirm replies, old-cookie denial, receipt equality and one PAYMENT posting. Opening balances are checked separately by the ledger assertions. The harness closes gateway instances in-process. OS crashes, multi-host failover and recovery after token refresh remain unverified.

Independent Python and code re-review passed after rejecting temporary database paths, failing closed on missing rows, timing out idle browser connections and distinguishing opening balances from payments. All 38 gateway tests passed. The pinned Docker run passed before the final recovery path checks. Later Docker retries encountered host storage exhaustion and engine timeouts. For the final run set PG_BIN to the native bin directory of PostgreSQL 16.13 and run `python tests/wallet/run_restart_native.py` from the repository root. Use a private temporary directory. The native test uses the same Flyway files, fixture SQL, Core JAR, Chrome scenario and journal checks. The first native run exposed local timestamps. Starting PostgreSQL in UTC preserved the outbox schema requirement. Independent reviewers verified the corrected run and clean shutdown. This fallback does not establish Docker recovery or release gate acceptance.

## Optional Scam Check

[Chrome integration evidence](check-run.txt) covers the advisory portion of WF-01, FR-06 and FR-07. Start a TLS Core and Protect with the recovery configuration above. Run the [tenant check and image workers](../WP06/progress.md) separately. The interactive demo provisions temporary workers for its disposable database. Open the optional check panel before payment. Use only synthetic data. The image-only test runs the isolated Vietnamese decoder on a generated fixture with unknown QR reputation. The mixed test injects synthetic V19 spans and a locally flagged QR after an actual upload. Neither path creates an intent or opens a link.

One check is active per gateway session so users have a single withdrawal target. Start another after withdrawal. Recovery stores a keyed text fingerprint, image digest, grant, retry and receipt metadata. Advice is read from Core. During mixed processing, ordinary polls carry no text. A visible panel can supply text once after a matching ready-to-resume response. After closure or reload the user may need to resubmit the same inputs. Withdrawal removes access to results. It does not certify physical deletion.

Independent Python and browser review reproduced two issues. A second tab with different input could receive a prior verdict. A closed panel could resend pending text after another tab withdrew consent. Input validation now precedes receipt lookup. Closing or hiding clears pending text. The initial two-tab test required a shared Chrome context. The final run passed both the duplicate-input unit regression and the live two-tab scenario. Independent Python, JavaScript and code re-review passed the scoped changes. No evaluation of classifier quality, accessibility sign-off, highlighted source spans, deletion receipts or transfer binding is claimed here. Gate A stands and B through E remain open.

### Live Protect demo workers

The [demo exercise](demo-run.txt) uses the same disposable fixture as the interactive launcher. It provisions three scoped database logins and independent polling threads so OCR does not block check expiry or online purge. The temporary store is created exclusively for the tenant. The purge journal is separate. A mismatched decoder stops startup. A worker exception stops the listener. Enter quit to dispose of the session and rerun the launcher. The state key and journal are temporary, so this launcher is unsuitable for persistent deployments.

Use python tests/wallet/run_demo_checks.py to exercise mixed input and withdrawal with the real local decoder. Initial runs exposed a missing OpenAPI path mapping and then a PARTIAL receipt because the sandbox lacked a tenant marker. Added the mapping and provisioned the marker without relaxing purge checks. Independent review also reproduced continued HTTP service after worker failure. The corrected test requires the listener to close and the failure to be reported without private details. Python and code re-review passed. The test locates the deletion request through fixture SQL and reads its schema-checked owner receipt through Core. V51 adds receipt lookup below. COMPLETED_ONLINE leaves BACKUP_PENDING. This is partial WP15 demo evidence only.

## Owner deletion history

FR-09, NFR-13, NFR-21 and WF-09 remain in progress. K6's approved fields and owner boundary are unchanged. See the [V51 integration run](receipt-run.txt). Under Quyền riêng tư, open Biên nhận xóa ảnh to read five receipts at a time, newest requests first. Use the older-page control to continue or refresh to return to the first page. A receipt number remains available after withdrawal and reload. The online completion entry explicitly identifies the outstanding backup and earliest eligible completion time.

The internal Protect endpoint uses the existing public receipt projection. A receipt UUID from the same owner and tenant selects the next page by immutable request time and ID. This avoids exposing evidence IDs, internal reasons, paths or exception records. The gateway accepts only canonical UUIDs. Closing the panel or a failed request removes old entries. A new request can refresh the list.

The V50 baseline returned "AssertionError: 404" for the new list. The first V51 run accepted valid cursors but used resource lookup semantics for malformed cursors. The gateway regression then returned "E assert 503 == 400". Explicit validation before lookup now returns 400. A syntactically valid foreign or unknown ID returns 404. The integration suite checks two pages against the six individual Core responses, including requests originating from consent withdrawal. Independent code, Python and JavaScript reviews passed after correction. The reviewer used a simulated two-page response in Chrome at 320 px. The TLS demo exercises a real receipt and a dropped refresh. Backup completion and downstream deletion coverage are separate acceptance items.

## WF-01 · Optional checked image on a transfer

[Measured on V52](link-run.txt). WF-01, FR-03, FR-04, FR-06, FR-38, NFR-21 and WP04/06/10 remain IN_PROGRESS in the trace. The same Core package was used in disposable databases. The release trace archive and gate verdicts are separate. Gate A is unchanged.

Open the check panel, submit a synthetic image with consent and create a transfer. Review the amount and masked destination. Choose Gắn ảnh và đánh giá lại only if the image belongs to this request. A mixed check attaches the image alone. An explicit click uses the active transfer ID, ETag, check ID and session generation. The internal command derives consent and the exact single image revision in PostgreSQL. Its retry key is stable across encrypted session recovery. State is read again after mutation. Existing V23 rules invalidate earlier approvals and require a new decision. The selected image remains a candidate. The warning in this run comes from the sandbox recipient fixture. No claim about model quality, payee match, verified context or automatic payment follows.

The first gateway regression failed with “TypeError: 'Mock' object is not subscriptable”. Independent Core review then found a failed version check could be retried with the same key and a different version. The TLS reproduction reported “AssertionError: 200”. Persisting terminal business rejections now yields “PASS text-only and outsiders denied, terminal rejected keys cannot bind after readiness or changed If-Match”. Revoked jobs now give scoped 404. Transfer version and link status are read in one snapshot. A second review caught a lock inversion. Only replay prechecks the job under a shared lock. New commands acquire the source through the existing binding routine and revalidate the job before commit. A live withdrawal race left zero active bindings.

Independent Python review reproduced an old retry removing a newer acknowledgment, “AssertionError: assert None == ('new', 'latest-ack')”. The gateway now compares the current decision before clearing a completion. The targeted regression returned “1 passed, 14 deselected in 0.77s”. Independent JavaScript review found delayed script startup, keyboard focus loss during polling and out-of-order withdrawal responses, including a closed panel. The corrected assets passed eight intercepted polls and the delayed and lost withdrawal tests. The live demo exercised delayed script loading, focus, a lost link response, an invalidated warning acknowledgment, a closed panel during withdrawal, a delayed link response and cancellation on intent version 3. Both transfers were cancelled with zero postings. The separate wallet regression retained four expected postings in eight ordinary scenarios. Independent code, Python and JavaScript re-reviews passed for this scope.

Online erasure leaves backup deletion pending. The test image generator emitted a Pillow palette transparency warning. The decoder completed. Directory comparison in Protect, source highlighting, calibrated risk use, accessibility evaluation and the full WF-01 pack remain open.

### FR-37 · Optional recipient comparison

The [V53 run](../WP04/payee-v53-run.txt) covers four mock directory outcomes on 320px Chrome, explicit PAYEE_CHECK consent, a dropped response, a stale result, concurrent withdrawal, cancellation and zero postings. Protect distinguishes the wallet alias from the expected and registered directory names. Each comparison requires an explicit action. It never confirms payment or changes the recipient. WF-07 remains in progress. The ordinary wallet regression exercised recovery without an upload.

Independent Python review reproduced a duplicate cancellation that displayed “WITHDRAWN” while a separate consent was active. The gateway now looks up the current owner grant and requires a fresh withdrawal action. The gateway regressions passed, then “58 passed in 2.70s”. JavaScript review corrected ambiguous alias wording. Independent code, Python and JavaScript re-reviews passed. WP15 uses eight synthetic recipients with the isolated decoder account key. The demo uses no external directory. The image regression retained the Pillow palette warning and completed OCR. Backup erasure, formal accessibility, user evaluation and release gates remain open.

### RC-T13 · Funds spent during or after review

The [V54 run](funds-v54-run.txt) covers WP02, WP10 and WP11, including FR-41, WF-02 and NFR-08. These remain in progress for integrated acceptance. The payer starts with 10,000,000 VND. Only competing transfers of 6,000,000, 3,000,000 and 750,000 VND debit this account. The held transfers use assigned staff proposals and independent approvals. Each failed confirmation yields a 422, one revoked and unused grant, no authorization and unchanged payments. The old confirmation returns 412. Reevaluation produces a new decision and HOLD before payer cancellation.

Initial results included “3 failed, 1 passed, 31 deselected in 0.97s” and “Actual value: Cần kiểm tra trạng thái”. The session-only correction passed direct and browser-loss checks. Review highlighted the need to spend while still HELD. Suppressing the committed Core reply also reproduced “Actual value: Chưa thể kiểm tra giao dịch. Tiền chưa chuyển.” The final implementation reads the current notice from Core. Chrome at 320px verified the exact insufficient-funds notice and next steps on reload, a single confirmation, and removal of the notice after fresh evaluation. Two debits took place while HELD and one after release. One response was dropped at each boundary in separate cases. The third case had no injected loss. Independent JavaScript, Python and Core re-reviews passed.

The separate WP02 trusted SQL fixture failed with “ERROR:  REEVALUATION_REQUIRED” at check_tag_grant because it omitted the proposal decision. It now binds the current HELD decision and caps the grant at the earliest deadline. The existing trigger remains enabled. “PASS amount and ownership, expiry, authority change, scoped review release and revocation” and “PASS restart, pagination, receipt replay” followed. Independent review passed. The staff API suite runs separately. Core-only reconciliation ran through the Makefile with matching debit and credit totals of 10,005,000 VND in its separate fixture. No integrated Gate B verdict follows.

### Protect browser command

[Clean run c96e0c2](browser-suite.json) covers parts of WF-01, WF-02, WF-05, WF-07 and RC-T13 under SPEC A9.3. The WF-05 trace now records progress on reports and appeals. The original failure was “mingw32-make: *** No rule to make target 'test-e2e'.  Stop.” After adding the runner, independent review reproduced execution during a dry run and found a Windows-only PostgreSQL prerequisite, missing payee decoder checks, transient source drift and unsafe report replacement. Two regression probes returned “2 failed, 9 deselected in 0.27s”. After fixes the runner tests returned “11 passed in 0.99s”. Ruff and independent code and Python reviews passed.

The Windows command in the [README](../../README.md#protect-browser-checks) ran with the silent flag and the local Python environment. Maven reported “Tests run: 45, Failures: 0, Errors: 0, Skipped: 0”. The aggregate reported “PASS 11 Protect suites build\test-e2e.json”. The [runner](../../tests/wallet/browser_suite.py) lists each required marker. Browser subprocess output stays out of the published report because it may include transient session data. The checks compare source and JAR at suite boundaries and protect against observed drift between suites. They do not attest to an immutable host.

Independent code and Python re-review compared the clean report with the build log and JAR after execution. Both passed.

Each suite starts a disposable Core and PostgreSQL. The demo exercises local workers. Directory, proof and risk fixtures are synthetic. Image paths include local OCR and an injected mixed-input result. This run does not establish a shared live stack, blind evaluation, complete WF-01–10 coverage, accessibility, a UX study or Gate E.
