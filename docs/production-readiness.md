# ScamGuard Protect production-readiness review

Updated 2026-12-30.

## Current decision

The Protect browser flow is usable in the disposable gateway and Core environment. The Pillow image-processing advisory has an owner-approved temporary exception with bounded mitigation and a re-scan deadline. The release remains blocked by the measured capacity/SLO gap and other production evidence gaps.

## Evidence

| Area | Result | Evidence |
|---|---|---|
| Browser user journey | Pass | `tests/wallet/run_protect.py` completed successfully with installed Chrome against Spring Boot Core and PostgreSQL, including loopback auth, six responsive widths, URL scan, delayed input, lost confirmation, WARN, DEGRADED, STEP_UP, HELD, DENIED, RETRY_REQUIRED, cancellation, review release, notifications and K4 lease recovery. The Contract Alpha workflow now installs pinned Playwright Chromium and runs this suite after WP02 |
| Python regression | Partial | `.venv\\Scripts\\python.exe -m pytest -q` reports `275 passed, 2 subtests passed, 6 Docker setup errors`. The non-Docker tests and contract checks pass. The six feature errors fail fast with `Docker Linux engine unavailable` because the local Docker API timed out, so this is not a green full-suite result |
| Protect and URL tests | Pass | `services/protect/test_server.py services/protect/test_url_scan.py` reports `63 passed` |
| Session bootstrap rotation | Pass as a sandbox control | Protect HTTP tests and Chrome restart harness verify per-bootstrap and restart cookie rotation, idle and absolute expiry, and fresh bootstrap after expiry. Production identity-provider revocation remains open |
| Java Core tests | Pass | `mvn -B -ntp -f services/core/pom.xml test` reports `52` tests with zero failures and zero errors, including health and bounded Prometheus metrics endpoint tests |
| Core readiness endpoint | Pass as a sandbox control | Public `GET /actuator/health` reports Core process and database connectivity. It returns `200` with `status=UP` and `database=UP`; database failure returns `503` with `status=DOWN`. Migration and smoke checks remain separate. Verified by `services/core/src/test/java/sentinel/HealthHttpTest.java` and a live disposable PostgreSQL smoke request |
| Contract gate | Pass | `17 passed` plus Python, TypeScript and Java shared-vector checks |
| Database lifecycle | Pass as a sandbox control | `tests/db/run.py` passed clean migration through V56, upgrade from V1, event checks, pg_dump/pg_restore into a fresh database and restore fences. Provider backup expiry and production RPO/RTO remain open |
| Cross-package sandbox slices | Pass as partial evidence | `tests/api/run.py`, `tests/payee/run_payee.py`, `tests/cases/run_cases.py`, `run_decision.py`, `run_review.py`, `run_capacity.py`, `run_routing.py`, all evidence runners, `tests/risk/run_shadow.py`, `tests/risk/parity.py` and `tests/wallet/run_reconcile.py` passed on disposable PostgreSQL. The latest shadow and parity runs accepted the regenerated scikit-learn B2 bundle through Java Core. This does not close Gate B–E |
| Static UI dogfood | Pass | Chrome accessibility-tree review at `dogfood-output/report.md`, no new defects |
| Accessibility and layout | Pass | Keyboard disclosure checks, skip-link focus, six viewport widths and mobile overflow assertions pass |
| Visual detector | Pass with advisory | Contrast and mobile text-size findings were fixed. The remaining nested-card warning is intentional accordion structure |
| Secret scan | Pass | gitleaks reports `no leaks found` |
| Runtime telemetry | Partial sandbox control | Protect and Core expose bounded Prometheus text metrics. Core now exports fixed latency buckets, both return opaque correlation IDs where applicable, and Protect forwards a W3C trace context to Core. Scraping, alert routing, retention and dashboard ownership remain open |
| Capacity probe | Fail target, evidence captured | `tests/wallet/run_capacity_probe.py` offered 200 creates with 32 clients using 32 distinct payer accounts and recipients at the Core Hikari pool default of 64. The latest rerun returned 200 valid responses, p50 3095ms, p95 5299ms, p99 5331ms and 0/200 within 400ms. The rerun artifact is [`capacity-probe-rerun-2026-12-30.json`](evidence/capacity-probe-rerun-2026-12-30.json). The matrix still shows 125ms single-request p95 and 672ms p95 at 32 concurrent requests, so the gap is saturation and queueing. This is a measured sandbox result and blocks any 200 RPS SLO claim |
| Protect runtime static scan | Pass | Bandit scanned `server.py`, `url_scan.py`, `payee.py` and `scam.py` with `0` findings |
| Full source dependency scan | Pass with time-boxed exception | `scripts/dependency_gate.py` runs `osv-scanner scan source <repository> --recursive` and requires the 12 checked-in manifests. The latest scan reports only `GHSA-rr9w-vmjp-9cg9` for `Pillow 13.0.0`, covered by the owner-approved exception in [`docs/dependency-policy.json`](dependency-policy.json) through 2027-01-29 with re-scan due 2027-01-15. LightGBM is no longer present in source requirements and no LightGBM advisory remains in the scan |
| Docker integration runtime | Blocked | WSL2 reports `docker-desktop` as running and the `desktop-linux` context exists, but bounded `docker version` and `docker desktop status` probes both timed out. See [`docker-runtime-probe-2026-12-30.json`](evidence/docker-runtime-probe-2026-12-30.json) |
| pip-audit | Pass for `requirements.txt` | `pip-audit -r requirements.txt` reports no known vulnerabilities. The full-source OSV scan passes under the owner-approved, time-boxed Pillow exception in the dependency policy |

## Browser-test reliability changes

The status control now waits for visible and enabled state before a click. K4 checks the real response repeatedly for a bounded period after the Core lease expires. It only retries when the gateway still reports `OPERATION_IN_PROGRESS`, and fails with the last user-visible error for any other response. The gateway thread is shut down and joined during cleanup.

The recorded Chrome suite remains a pass. A fresh rerun after the latest Core artifact rebuild completed successfully with Docker Desktop and Chrome, including the disclosure, URL scan, notification and lease-recovery checks listed above.

## Production blockers

1. Re-scan the Pillow exception by 2027-01-15 and before the 2027-01-29 expiry. Keep image parsing in a sandbox with resource limits and reject unsupported formats before decoding.
2. Resolve the measured capacity gap before claiming NFR-01 or NFR-16. The current 200 RPS sandbox burst with distinct payer fixtures still missed the 400ms target by a wide margin after the pool increase. Use the [capacity matrix](evidence/capacity-probe-matrix-2026-12-30.json) to tune queueing and concurrency rather than weakening the target.
   A follow-up pool-size experiment at 128 connections measured p95 5071ms and 0/200 within 400ms. It improved the observed queue slightly but does not justify changing the default without a PostgreSQL connection-budget review. See [the experiment](evidence/capacity-probe-pool-128-2026-12-30.json).
3. Keep the Core and gateway browser suite as a release check. It exercises the real HTTP boundary and disposable PostgreSQL database.
4. Re-run the Docker-dependent feature suite, database lifecycle gate and capacity probe on a healthy Docker Linux engine. Follow the [Docker runtime recovery runbook](runbooks/docker-runtime-recovery.md). CLI and SDK preflight now bound the failure and report the infrastructure blocker, but they do not substitute for successful integration evidence.

## Operations artifacts

The checked-in [sandbox release manifest](../deploy/sandbox/release-manifest.json) records component readiness and explicit gaps for session rotation, telemetry, SLO measurement, capacity, backup/restore and rollback. A separate [production-candidate manifest](../deploy/production/release-manifest.json) now defines the deployment handoff fields, health checks, rollback target, [observability candidate](../deploy/production/observability.yaml) with owned alert rules, [backup policy candidate](../deploy/production/backup-policy.yaml) with RPO/RTO and expiry checks, and [identity policy candidate](../deploy/production/identity-policy.yaml) with revocation and re-authentication requirements. It remains explicitly blocked until those fields have real deployment values, notification routing, provider retention, identity-provider binding and measured evidence. The [dependency gate](runbooks/dependency-release-gate.md), [session rotation](runbooks/session-rotation.md), [telemetry](runbooks/telemetry.md), [backup/restore](runbooks/backup-restore-verification.md) and [rollback](runbooks/rollback.md) runbooks are execution guides. They do not turn unmeasured or failed sandbox targets into production evidence.

The Protect gateway runtime does not import Pillow. Pillow is isolated to the evidence and simulator environments. The current evidence decoder accepts PNG and JPEG only, caps input bytes and pixels, rejects animation, and does not call Pillow `ImageMath`. The offline risk pipeline uses scikit-learn `GradientBoostingRegressor` and exports a bounded, Java-compatible tree candidate. These are useful mitigations, but they do not replace dependency remediation.

## Cross-package verification boundary

The new local runs prove that the current WP03, WP04, WP05, WP08, WP11 and WP12 slices can execute together against the sandbox Core and disposable PostgreSQL. They do not prove external broker delivery, provider settlement, measured SLOs, production backup expiry, independent model evaluation or a Gate B–E approval. The release-gate table remains authoritative for those decisions.

## Adopted product patterns

- URL results expose score, verdict, action, human-readable reasons and provider provenance.
- Offline feed adapters carry source, license, UTC freshness and SHA-256 provenance. This boundary can consume URLhaus, OpenPhish or PhishTank only after terms and credentials are reviewed.
- Transfer states keep the user in control after timeouts and lost responses. The receipt remains stable after reload.
- Review, cancellation, appeal, support and notification states are visible in the same user journey.

Useful primary references include [URLhaus Community API](https://urlhaus.abuse.ch/api/), [Google Safe Browsing APIs](https://developers.google.com/safe-browsing/v4), [Phishing.Database](https://github.com/mitchellkrogza/Phishing.Database), [OpenPhish public feed](https://github.com/openphish/public_feed), and [Wise online safety guidance](https://wise.com/help/articles/2932690/how-to-stay-safe-online).

## Gate note

`gate_a.py` now validates the release manifest and runs the recursive full-source dependency gate before its final clean-checkout requirement. The dependency gate now passes under the owner-approved Pillow exception. A clean checkout is unavailable because the requested changes are uncommitted.

The latest replay reached the clean migration, V1 upgrade, restore, release-manifest, Gitleaks, Python, Maven, Chrome Protect, Chrome restart, dependency-gate and reconcile checks successfully. The disposable cross-package runs remain evidence only, so Gate B–E results remain open.
