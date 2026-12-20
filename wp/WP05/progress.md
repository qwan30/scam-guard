# WP05 risk progress

The current candidate carries the WP02 risk boundary into WP05. `RiskPolicy` evaluates the advisory outside the database transaction with a 250 ms timeout. It maps clear, new recipient, identity check, review, restricted, missing, partial and offline signals to the approved result contract. `Decisions` stores the feature snapshot, reason, operational status, policy version and expiry before Core commits the intent result.

The WP02 wallet runner passed the ALLOW, WARN, STEP_UP, HOLD, DENY, DEGRADED, RETRY and UNAVAILABLE paths, control completion, supersession and advisory timeout cases. This is evidence for the existing sandbox risk seam. Independent WP05 review, baseline comparison, calibration and integrated evidence use remain open.

The sandbox advisory is a deterministic fixture. No model, production champion or real fraud performance claim is present.

## Development fitting · FR-11 and FR-23

The training command checks a pinned development export, ordered identities and split cutoffs before fitting B0 sandbox points, B1 regularized logistic regression and B2 LightGBM. It excludes unknown and revoked targets. The event history retains prior attempted transfers available at decision time. A payee observation requires an explicit live interval. The current simulator supplies no directory result, so all generated payee features use UNAVAILABLE. A separate regression exercises the four payee statuses.

The [development run](development-run.txt) uses 90 active days with three additional 30-day gaps for label maturity. The gaps reset recent windows. The split shares returning users and is unsuitable for household generalization. The development digest verifies bytes only. No source authorization, final evaluation, deployment approval or promotion is implied. B0 points remain illustrative. Candidate selection uses validation average precision. Platt fitting uses calibration only. Nonpositive slopes fall back to calibration prevalence, which happened for B0. Inclusive thresholds on validation negatives reject tied groups if needed, including all B0 predictions on this run. This is a negative result for ranking. No model has replaced the online fixture.

Independent ML review found missing expiry checks, a generator seed exposed in the development manifest and a misleading AP field. Expiry is now mandatory, development metadata uses an allowlist, and selection AP and exported validation AP are recorded separately. The synthetic generator and training seeds differ. Final evaluation still requires a separately controlled blinded source and approved manifest.
