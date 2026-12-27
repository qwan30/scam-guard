# WP08 investigation workflow

## HOLD queue integration in progress

WF-03, WF-04, FR-16, FR-31 and FR-42 have partial coverage. V12 and CaseController expose the queue, case detail, assignment and intent links. The queue orders by SLA deadline and UUID so overdue cases remain visible. Signed cursors bind tenant, actor and collection. Analysts with CASE_QUEUE can see unassigned open cases and their own cases. Only the assignee can read intent links. Handover cuts off the former assignee, including replay. The assignment transaction advances the open review revision, records history, audit and outbox, and leaves the transfer held.

## Local evidence

Before implementation the HTTP runner failed at the consumer denial assertion. Independent review identified a broken regex replacement in the shared contract checker. The corrected checker normalizes both transfer and case UUID paths. Independent re-review passed after batching timeline reads by page and confirming ordered history across handover. The verdict covers the HOLD queue slice only.

Rebuild with `mvn -B -ntp -f services/core/pom.xml clean package` and run the following from the repository root with assertions enabled and the WP02 database dependencies installed.

- `python tests/cases/run_cases.py` passed against PostgreSQL 16.13 after Flyway V12. Two analysts raced for one case. One received 200, the other 404. The run checked handover, withdrawn role, stale ETag, replay, one audit entry, updated review revision, signed pagination, intent access and event schemas.
- `python tests/payee/run_payee.py` passed recipient checks on the same JAR.
- `python tests/wallet/run.py` passed wallet regressions including competing debits, JVM crash, replay and receipt checks.

Maven reported 31 tests, zero failures, errors or skips. JAR SHA-256 was BCC323F34C2AE063EFC89AD03F7D473E5C2568CF5C57CCA3AB0D8531A42A604A.

The HOLD fixture still uses deterministic scoring. Proposal and independent approval, grouping, report drilldown, export, escalation, workload prioritization, large-volume plans, accessibility and UI evaluation remain open. This run grants no release gate.

## K1 decision access

The consumer denial assertion failed before the endpoint existed. V13 checks the active session and analyst grant, locks the assigned case and active membership for the read, and journals successful reads without copying decision contents to audit. The immutable decision ID selects its own representation. This covers the read side of FR-20. It confers no approval authority.

The rebuilt JAR SHA-256 was BBE6799788076DAD67BB5B25AFA9EAE7C2CB8C004AB0CDC1F8F1CBB9AD5FCA4F. Maven passed 31 tests. An independent run of **python tests/cases/run_decision.py** against PostgreSQL 16.13 verified the response schema, consumer denial, unassigned and cross-tenant denial, handover, inactive membership, audit count and session revocation. Independent source review found no actionable issues. The wallet regression results above belong to the V12 candidate.

## Scoped HOLD review

See [WP11](../WP11/progress.md) for the human review design and limits. The reviewer only receives pending proposal fields and the hash needed to approve the exact request. The full decision stays with the assigned analyst. Live grants expire at the earliest of 120 seconds after approval, request expiry, intent expiry and the original hold deadline.

### Review and repairs

1. The first run failed on the missing case review list with HTTP 404. Three additive read routes now expose analyst requests, the assigned reviewer inbox and proposal detail.
2. REQUEST_MORE repeated an INVESTIGATING timeline entry with the original request time. The timeline now reads approval time when present. The independent review also found that rejected commands rolled back their idempotency keys. Replaying an incorrect hash now returns the original rejection. Changing the hash under the same key returns IDEMPOTENCY_CONFLICT.
3. A shared case initially rejected a proposal with 409. Independent request revisions now allow a release and denial in the same case. The test uses SQL only to arrange the two memberships after creating both held transfers through HTTP. The product grouping and transfer-of-membership workflow remains open.
4. Independent review reproduced a reassignment risk. A self-assignment returned 200 and advanced the case version while a proposal was pending. Under the case lock, the HTTP handler now returns 409 for live proposals and issued grants. Both regression checks passed.
5. A lifetime assertion failed because the grant could last until the original hold deadline. The 120-second cap now applies to the grant and each superseding review decision. Independent re-review approved the fixes and compared packaged V14 with the source.

### Local run

The V14 candidate JAR SHA-256 is 8D4947B6B84CF739F46F8E109A13805574CCB73E4E59E0928C761DF67057617E. The Maven build passed 31 tests. The API suite validated 98 operations. Run **python tests/cases/run_review.py** after building the JAR and preparing the WP02 database dependencies. The **review-integration** Make target also includes the wallet regressions and dependency scan.

PostgreSQL 16.13 applied and validated 14 migrations. The review suite checked assignment, two-person approval, scoped pagination, malformed proposal hash rejection, stale version, retries across aliases, handover protection, release, denial, further information, expiry, changed authority, insufficient funds, grant consumption and journal invariants. Cancellation won the concurrent run. Approval followed by a stale cancellation was tested separately. This does not establish a race frequency or production reliability.

Explicit manual review creation, reporting, end-to-end case grouping, reviewer workload and escalation, and UI acceptance remain open. The shared-case test does not exercise a user-facing merge. Gate A remains historical. No Gate B–E result is declared.

## Reviewer capacity, FR-42 and NFR-18

GET /investigate/capacity requires current analyst access. The sandbox counts one slot per active CASE_QUEUE reviewer. Any unexpired PROPOSED request occupies that reviewer's slot. The pending count includes unexpired OPEN and PROPOSED requests and can be filtered by either status. The slot count always considers all proposals. This estimates concurrent staffing from grants, not actual staffed minutes or throughput.

V15 records changes to user status, reviewer grants and request state in the same transaction. Historical queries use database observation timestamps with microsecond precision. The initial snapshot starts at migration time. There is no pre-migration reconstruction or commit-time watermark. Expired work falls out of the active count but stays visible in the case queue. This endpoint does not authorize a disposition.

The consumer authorization assertion failed before implementation. Independent review found acceptance of midnight expressed as 24:00 and rejection of nine fractional digits. Strict parsing now rejects invalid dates and truncates fractional seconds to database precision. The second review requested a stronger revocation check. The expanded integration test observed one idle slot, zero after withdrawal and one after reinstatement. The previous snapshot stayed unchanged.

The candidate JAR SHA-256 was 1DE38513255F098D4F162766F4BB4ABBFFCFB5C6B76CAEE2489015E5D2485607. Maven passed 31 tests. PostgreSQL 16.13 validated V15. The capacity, queue, assigned-decision and human review runners passed, including two tenants sharing a user ID, backlog exceeding staffed slots and no automatic approval. See [run excerpts](capacity-run.txt). Workload distribution, shift service times, escalation, overdue lane metrics and the million-attempt drill remain open.

## Concurrent assignment

V16 serializes dispatch per tenant with a transaction-scoped advisory lock. The command rechecks expiry after waiting and reads committed reviewer workload before assignment. A four-request barrier test produced [4, 0] under UUID-only assignment and [2, 2] after the change. Each request appeared once across both inboxes. Independent review approved the concurrency change. The test does not establish throughput, starvation bounds or review quality.

Candidate JAR SHA-256 8434FC12AF3FDF27A27AA0C512BAD8828317B7FBD4FB50BF963F22586B5ED806 passed 31 Maven tests and the routing, human review and capacity HTTP runners against PostgreSQL 16.13. See [run excerpts](dispatch-run.txt).

## Held transfer follow-up (FR-36, FR-41)

[Chrome and Core drill](../WP10/review-run.txt) uses separate assigned analyst and reviewer sessions via the case API. The payer refreshes and reloads after denial or release. Release still requires explicit confirmation. The gateway remembers a previously observed hold only for explanatory text during the active session. Core controls every available action. Staff roles are provisioned by the fixture. Reports, appeals and notifications remain open.

## Incident support (V43, G18, WF-08, FR-36, FR-40)

The [V43 drill](../WP10/incident-run.txt) exercises incident submission for multiple owned posted transfers, one receipt for concurrent retries, role revocation and a signed owner-specific timeline cursor. The browser submits the active payment and supports later lookup by incident ID. The in-memory gateway keeps a pending request until recovery and requires the matching receipt on a new transfer. The receipt ID must be saved before ending the disposable session.

Analysts use the guarded database command incident_act for triage, investigation, action requests and outcomes. A tenant login named sg_incident_<tenant UUID> with sentinel_incident membership performs close and reopen through incident_service. History, audit, outbox and pending in-app notifications advance together. Each open revision sets a simulated 24-hour next-update target. There is no automated escalation yet. Only INCONCLUSIVE is supported because payment evidence alone cannot establish fraud or verified loss. Evidence supplements, verified determinations, appeals, staff UI, cross-session recovery and user evaluation remain open.

Independent review found that account reassignment could let an original recipient triage their own complaint. The guard now checks the recorded decision dependency as well as current ownership. Review also reproduced loss of the incident reference after an interrupted response. Browser and gateway checks now preserve the reference, reject stale tabs and refuse to combine timeline pages from different revisions. Java/SQL, Python and JavaScript re-reviews passed.

## Independent appeal (V44, G18, WF-08, FR-09, FR-36, FR-40)

The [V44 regression](../WP10/appeal-run.txt) uses an owner, an independent reviewer, other staff and a tenant delivery login. The consumer can contest a denied transfer or a specific incident outcome. Closing the incident preserves the outcome revision. The existing Reason field carries INCIDENT_OUTCOME_<revision> so delayed submissions cannot attach to a newer determination. The owner can look up an appeal by ID. The gateway keeps receipts in memory for the session.

A reviewer claims a submission through appeal_act, begins review via POST /appeals/{id}/reviews, and records uphold, overturn or inconclusive through appeal_act with a reason and the linked decision or outcome. The evidence link establishes what was reviewed. The sandbox does not independently verify the merits of the judgment. Notification delivery records NOTIFIED only after the tenant worker writes its receipt. A successful appeal does not post, refund, reopen or authorize a transfer. Any new transfer requires a fresh decision.

Review found duplicate receipt display after closure and a risk of stranding an appeal when reopening the underlying incident. The UI keys by outcome revision. Reopening locks the incident at READ COMMITTED and refuses while an appeal is submitted, assigned or under review. The earlier V43 limitation on appeals is superseded for these paths. Staff workbench, escalations, supplemental evidence and durable customer sessions remain open. The linked requirements remain IN_PROGRESS.

## Supplemental evidence (V45, G16, WF-08, FR-40)

[Integration record](../WP10/request-run.txt). An assigned analyst requests EVIDENCE_CHECK against an active HELD membership with the current case ETag. For multiple matching intents the earliest deadline wins, with ID as tie breaker. One OPEN request per case and owner prevents overlapping solicitations. No case, SLA, hold or payment update accompanies the request.

The owner's EVIDENCE_REQUEST_OPEN inbox ID doubles as request ID so the existing API can address the initial request version 1 independently of the notification ETag. A response links the latest READY revisions under one live consent. Separate revision references allow purge to remove links. Only the current assigned analyst can read those references through evidence_request_refs. Withdrawal blocks access and response replay. Owners can decline. Analysts cancel via evidence_request_act. There is no new public cancel endpoint.

Run python -m pipeline.notifications --expire-requests --tenant <uuid> --batch 100 --interval 5 with REQUEST_DSN for a dedicated sg_request_<uuid> login in sentinel_request. The deadline applies even between sweeps. A completed decline can replay after the deadline. The worker uses a transaction per batch and skips locked rows. Schedule notification dispatch separately.

The integration uses real TLS Core, storage and database transitions with synthetic scan and extraction results. The customer attachment UI, deadline display, non-hold case types, staff workbench and release evidence remain open. FR-40 stays IN_PROGRESS.

## Suspicious interaction and transfer reports (V46–47, G12, FR-08, FR-21)

[Report checks](../WP10/report-run.txt) cover owner receipts and status, assignment, reviewer separation and terminal revocation. Core accepts a saved recipient or owned transfer. Only three bounded reasons are accepted. For this sandbox the same reporter, subject and reason identify a report. Matching evidence revisions deduplicate across keys. A changed set conflicts. Five new reports per rolling hour is a local quota with a conservative one-hour retry hint. Each new report opens an independent priority-2 case with a 24-hour deadline. These settings have not been calibrated on production data.

In Protect, choose Báo cáo dấu hiệu lừa đảo. Keep the receipt ID for lookup across gateway sessions. API clients can also include evidence IDs with live consent. The V47 browser test submitted without attachments. [Attached report checks](../WP10/report-image-run.txt) cover the later Protect form. The assigned analyst lists the linked report and triages through report_act. Verification requires a different reviewer who cites the same current source revision and records corroboration. The test exercises authorization and provenance using synthetic processing results. It does not establish the factual accuracy of a reviewer judgment.

A report by itself does not label fraud, issue a tag, freeze an account or refund a payment. Revocation invalidates dependent tags and advances authority epochs. The test inserts a verified tag as a fixture. The V47 run predates tag issuance and expiry. Analyst workbench and user evaluation remain open. The transaction caller must roll back and retry SQLSTATE 40001 after dependency drift.

Independent review identified lock inversion, a partition assertion hardcoded to the aggregate ID and retry guidance for definitive conflicts. The revised flow claims the idempotency key first, locks authority resources before cases and tags, checks the dependency set again, derives Kafka keys from topics.json and clears rejected retries.

## Verified report tags

FR-21 spans WP08, WP04 and WP12. V48 captures the recipient mapping when a transfer or report is created. Historical unmapped records cannot acquire a new owner retroactively. A verified report with current consent and evidence can support one candidate per source revision. A separate reviewer verifies the tag through tag_verify. V49 compares the live source set and owner with the decision snapshot at review and payment. Expired tags stop contributing before the worker runs.

Run `python -m pipeline.tags --tenant <uuid> expire --batch 50 --interval 60` with TAG_DSN supplied by the sandbox secret store for the tenant login sg_tag_<uuid> in sentinel_tag. A supervisor must restart a failed worker. Use propose with the report version, confidence and timezone-aware deadline within 30 days. Use revoke with both tag and source versions and SOURCE_CORRECTED or SOURCE_REVOKED. Check the returned domain result before advancing. On serialization failure, retry the complete transaction with the same identifiers.

The independent review found that resolving a HOLD could skip an existing warning. The grant now covers only the original review reason. A separate warning requires acknowledgement. The database checks both scopes before accepting a released decision. This sandbox rule does not validate report accuracy or establish a fraud label.

[FR-21 run and SHA256 values](tag-run.txt) cover 41 Java tests, PostgreSQL upgrade and restore, the Chrome Protect regression and 100 Kafka envelopes. Independent Java/SQL and Python reviewers both returned PASS on the corrected scope and recorded execution. They inspected the run without repeating it. The tag test uses synthetic evidence processing and SQL staff commands. It verifies rejection after consent withdrawal. The independently reviewed follow-up passed on the same JAR with 120 Kafka envelopes. Explicit confirmation consumed the grant and posted once. Replaying the same key returned the original response. A second release lost authorization after consent withdrawal. FR-21 remains IN_PROGRESS pending broader correction and investigation evidence. Gate A is unchanged and B through E remain open.

## Staff commands for WF-05

G12 reserves report revocation for a reviewer. Route a withdrawal request to an independent reviewer. The receipt owner cannot change the report status. A consumer request intake flow is still open.

Run the internal command on a trusted Core host using the same wallet database and JWT configuration as the sandbox service. Keep those credentials on the host. Supply one staff bearer token without the Bearer prefix over standard input and close the stream. Never place it in arguments or a shell history. This entry point starts no HTTP listener.

`java -jar services/core/target/wallet-1.0.0.jar report-action VERB UUID VERSION REASON [EVIDENCE_UUID]`

| Verb | Resource | Reason | Evidence |
|---|---|---|---|
| triage | Report | SOURCE_CHECKED or NO_EVIDENCE | Supply only for SOURCE_CHECKED |
| verify | Report | CORROBORATED | Same live evidence used for triage |
| reject | Report | CONTRADICTED | Omit |
| inconclusive | Report | INSUFFICIENT | Omit |
| revoke | Report | SOURCE_REVOKED | Omit |
| verify-tag | Candidate tag | CORROBORATED | Inherited from the verified source |

Use the current resource version. Exit zero means OK. Reauthenticate on AUTHENTICATION_REQUIRED. Refresh and inspect the source on conflicts. After an uncertain result, repeat the identical command under the same principal and version. The database checks the assignment, live role, session and source revision, and records the actor in the audit history. Report verification and tag verification require separate reviewers.

[Staff CLI results](action-run.txt) include expired and malformed credentials, replay and separation of duties. Independent review passed after preserving AUTHENTICATION_REQUIRED on transaction expiry. The expired token test runs at entry. Mid-transaction expiry was inspected statically only.

### RC-T09 · Assigned report reconstruction

The [V54 run](projection-v54-run.txt) checks the absence of a case FK or case column on reports. An isolated SQL fixture closes one junction revision and inserts a corrected membership. The previous assignee sees no item and cannot triage. The new assignee triages successfully and sees the new report version. The two-item list rebuilds from active relationships before and after a Core restart. The old revision remains in history. Cross-principal and cross-case cursors fail, and the journal stays unchanged. This tests FR-42 read behavior. A staff correction command and full grouping workflow remain open.

The initial check failed with “AssertionError: report page retained the old ETag after reassociation”. The other three list checks also failed at the comparison of first and next page validators. The report, case, review and reconciliation exception lists now use the existing representation digest over the complete response including its observation time. This is a page validator. A command still needs the resource version. The rerun reported “PASS changed report membership invalidates the prior page validator”. All four comparisons, report lifecycle, assignment and approval regressions passed. Independent code and Python reviews passed. No change to the historical Gate A record or new gate decision.
