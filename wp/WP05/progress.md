# WP05 risk progress

The current candidate carries the WP02 risk boundary into WP05. `RiskPolicy` evaluates the advisory outside the database transaction with a 250 ms timeout. It maps clear, new recipient, identity check, review, restricted, missing, partial and offline signals to the approved result contract. `Decisions` stores the feature snapshot, reason, operational status, policy version and expiry before Core commits the intent result.

The WP02 wallet runner passed the ALLOW, WARN, STEP_UP, HOLD, DENY, DEGRADED, RETRY and UNAVAILABLE paths, control completion, supersession and advisory timeout cases. This is evidence for the existing sandbox risk seam. Independent WP05 review, baseline comparison, calibration and integrated evidence use remain open.

The sandbox advisory is a deterministic fixture. No model, production champion or real fraud performance claim is present.

## Development fitting · FR-11 and FR-23

The training command checks a pinned development export, ordered identities and split cutoffs before fitting B0 sandbox points, B1 regularized logistic regression and a B2 scikit-learn gradient-boosting baseline exported in the Java Core tree contract. It excludes unknown and revoked targets. The event history retains prior attempted transfers available at decision time. A payee observation requires an explicit live interval. The current simulator supplies no directory result, so all generated payee features use UNAVAILABLE. A separate regression exercises the four payee statuses.

The [development run](development-run.txt) uses 90 active days with three additional 30-day gaps for label maturity. The gaps reset recent windows. The split shares returning users and is unsuitable for household generalization. The development digest verifies bytes only. No source authorization, final evaluation, deployment approval or promotion is implied. B0 points remain illustrative. Candidate selection uses validation average precision. Platt fitting uses calibration only. Nonpositive slopes fall back to calibration prevalence, which happened for B0. Inclusive thresholds on validation negatives reject tied groups if needed, including all B0 predictions on this run. This is a negative result for ranking. No model has replaced the online fixture.

Independent ML review found missing expiry checks, a generator seed exposed in the development manifest and a misleading AP field. Expiry is now mandatory, development metadata uses an allowlist, and selection AP and exported validation AP are recorded separately. The synthetic generator and training seeds differ. Final evaluation still requires a separately controlled blinded source and approved manifest.

## V28 · Explicit sandbox risk authority

Core now reads an operator-provisioned signal under the tenant and payment recipient authority. No UUID suffix grants permission. Missing signals require retry. SQL checks allowed actions against the locked authority, requires a valid scoped grant for a review release and rejects unsupported denial. An operator signal change increments the tenant policy epoch to invalidate old decisions and grants. This conservative choice can cause unrelated transfers in the same tenant to retry. Test seeds supply the eight sandbox scenarios. They remain fixtures.

The [upgrade drill](authority-run.txt) archives services/core, contracts and tests/wallet/seed.sql from b54e0f7 into build/pre-v28, packages that Core and starts a disposable PostgreSQL instance at V27. After switching to V28 it attempts to confirm an earlier ALLOW before any new signal is provisioned. Review found the global migration could otherwise silently skip rows under forced RLS. SET LOCAL row_security = off makes such filtering an error. The live drill ran as postgres, with restricted-role failure reviewed statically. Both independent re-reviews passed.

## V29 development shadow scoring (FR-10, FR-11)

Enable WALLET_SHADOW_CAPTURE=true only on the synthetic sandbox Core. Default is off. Each captured vector uses the decision snapshot cutoff and is stored separately from payment authority. A savepoint bounds optional capture errors. The 50 ms lock wait and 500 ms statement timeout are sandbox choices after a single 75 ms timeout dropped cold-start samples twice. Monitor skipped captures in Core logs. Missing samples can bias comparisons. No latency gate is inferred.

Run the packaged Core with argument shadow-once for one pinned candidate and tenant per invocation. Set SHADOW_DATABASE_URL to a PostgreSQL JDBC URL, SHADOW_TENANT to the tenant UUID and SHADOW_PASSWORD for the sg_shadow_<tenant UUID> login inheriting sentinel_shadow. Supply SHADOW_MODEL and an independently pinned SHADOW_DIGEST. The [development drill](shadow-run.txt) computes the manifest pin locally for reproducibility only. The worker processes up to 128 pending vectors. It skips scoring on missing device input. Withdrawal retracts consent-linked rows and scores. Expired inputs are removed on polling after 30 days, so an idle tenant still needs scheduled cleanup.

Independent code, Python and ML reviewers passed the scoped changes after the isolation, opt-in, tenant suspension and nonconstant B0 probe fixes. Score parity covers identical input vectors. Full online feature parity, model approval, activation and final evaluation remain open.

## Local advisory deadline (NFR-01, K4)

RiskPolicy counts dispatch time and checks the monotonic clock again when the response becomes available. Provider failure or saturation returns UNAVAILABLE with no action. At the 250 ms deadline only the sandbox PARTIAL scenario uses the existing warning fallback. Each Core instance allows 64 concurrent provider calls. This sandbox limit gives headroom above 50 concurrent calls at a nominal 200 per second over 250 ms. It is a resource bound, not a throughput measurement. A non-cooperative provider occupies its slot until it actually exits. An indefinitely stalled provider pool requires operator recovery.

HTTP queueing and transport, persistence, optional shadow capture and financial posting remain outside this local timer. End-to-end NFR-01 measurement remains open. The [V29 regression record](v29-regression.txt) distinguishes the earlier shadow build from the subsequent deadline changes.

## K4 local timeout and transaction recovery (FR-03, NFR-01)

Run `python tests/wallet/run_k4.py` with assertions enabled after packaging Core. It provisions disposable PostgreSQL and a loopback wallet. The harness changes only its dedicated database, including disabling the test API login briefly. Never point it at a shared database.

The sandbox adapter delays PARTIAL and OFFLINE beyond the deadline. PARTIAL models the existing sandbox-warn-v1 policy fixture. Its DEGRADED warning must be acknowledged before confirmation. OFFLINE and missing input persist explicit null actions. This selection is limited to the synthetic authority fixture. Policy registry approval, production scoring and load testing remain separate.

The initial disconnect returned HTTP 500 because a rollback exception masked the database failure. The revised handler distinguishes a failed dependency from an uncertain transaction. A simulated SQL connection loss during decision insertion now yields 503 OUTCOME_UNKNOWN. GET returns EVALUATING without an action. The same key recovers after the 30-second lease. Disabling database access before confirmation produces 503 DEPENDENCY_UNAVAILABLE. A status read precedes retry and repeated confirmation produces one posting.

Review required actual advisory timeout, failure during decision persistence and coverage for SQL errors wrapping an I/O cause. The revised HTTP test checks 503 and absence of nonce or action. Independent Java and Python re-review passed. See the [K4 and wallet runs](k4-run.txt). These results do not establish Gate B or the end-to-end latency target.
Final independent evidence review matched seven hashes, the initial HTTP 500, 39 passing Maven tests, three K4 checks and eleven wallet regression results.

## A9.3 · CPU training command

[Local CLI evidence](baseline-cli.txt) covers development fitting for FR-11 and the WP15 setup path. The original Make invocation returned “No rule to make target 'train-baseline'.” Independent Python review then reproduced publication of an unlisted file beside a valid manifest. Four regressions initially reported “4 failed, 2 deselected in 12.58s”. The corrected build rejects unexpected files before fitting, destroys the temporary generator world before the trainer runs, normalizes the development manifest to LF and verifies exact inventories and hashes before publishing or reusing the bundle. The final suite reported “30 passed, 2 subtests passed in 64.19s (0:01:04)”.

The V54 shadow run initially failed with 409 REEVALUATION_REQUIRED. The fixture installs a directory after the original decision. V49 binds this authority at decision time. The updated test checks that the old decision cannot post, then obtains a fresh decision without withdrawn payee features and requires explicit confirmation. Independent code, Python and ML re-reviews passed. Two Windows runs produced the same manifest. Java and Python agreed on both operating points for 15,361 eligible development rows and 1,024 boundary probes. This does not measure out-of-sample quality, prove cross-platform reproducibility or qualify E01–E03 for Gate C. No promotion took place.

## Continuous development scoring

The [WP03/WP05/WP13 record](../WP13/continuous.md) covers a separate synthetic timeline, the observed B0 threshold error and its correction on 92a8e88. WF-06 has partial development and shadow evidence. The online champion and approval state remain unchanged.
