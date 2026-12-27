# Continuous development data and scorer parity

WP03, WP05 and WP13 contribute to FR-10, FR-11, FR-22, FR-23, FR-46 and WF-06. All remain in progress. [Evidence and digests](continuous.json) identify the development code and subsequent Java correction. This is a synthetic training and interoperability run only.

## Data card

The archived [90-day workload](../WP03/benchmark-fixture.json) has nine-day validation and calibration periods. Neither supplies a mature target at the next boundary. A separate generator creates a continuous 162-day development history starting at 2025-01-01 UTC. This preserves activity during the 30-day wait instead of resetting recent features. It changes traffic density. Neither this dataset nor the gapped CPU demo replaces the 90-day workload.

Only synthetic account and transfer fields are in runtime. A private manifest records the seed, generator and file digests. A separate outcomes file has one target per supervised attempt and no final labels. The generator uses separate random streams for traffic, identifiers and targets in each profile. Device changes and larger amounts increase simulated positive probability. Merchants, shared devices, new arrivals and late reports are synthetic. There is no evidence content or real payee signal. Missing payee information remains unavailable. Profiles are development tools and have no claim of independent authorship, external adjudication or population validity.

| Split | Active days, end excluded | Cutoff day | Positive | Negative | Unknown | Revoked | Eligible |
|---|---|---|---:|---:|---:|---:|---:|
| Train | 0–54 | 84 | 5,876 | 312,393 | 13,374 | 1,691 | 318,269 |
| Validation | 84–93 | 123 | 1,041 | 51,957 | 2,308 | 250 | 52,998 |
| Calibration | 123–132 | 162 | 1,001 | 52,079 | 2,205 | 270 | 53,080 |

All 1,000,000 attempts on 50,000 accounts enter the event stream. The 555,555 outside the three windows have no training targets. Features see the current request and earlier available history. The reader requires the exact target ID, window and 30-day maturity strictly before the cutoff. Unknown and revoked outcomes never enter fitting. Independent recount confirmed 367 validation and 307 calibration rows used sender history from a waiting period within their previous 24 hours.

## Reproduction

Use fresh local output folders with Python 3.12 and the batch and risk requirements. Keep the private root out of services. The last two commands require the packaged wallet, JDK 21 and the shadow test dependencies including local Docker PostgreSQL. The reviewed Windows run set OPENBLAS_NUM_THREADS to 1 and OMP_NUM_THREADS to 2 during fitting.

```powershell
$sourcePin = 'bc5447dd534433499460392331464443cbb1f912cd5608482d90cb4b02f69776'
$modelPin = 'f84b903a89b3a47b0cf6ac7f9c64ab7483d2884106af73691d8f5381ad589cf8'
.venv/Scripts/python -X utf8 simulator/sentinel-pay-sim/continuous.py build/continuous-271828-d --seed 271828 --profile scale
if ($LASTEXITCODE) { exit 1 }
.venv/Scripts/python -X utf8 -m pipeline.risk.continuous build/continuous-271828-d $sourcePin build/continuous-model-d --seed 137
if ($LASTEXITCODE) { exit 1 }
.venv/Scripts/python -X utf8 -u -m tests.risk.parity build/continuous-271828-d build/continuous-model-d $modelPin
if ($LASTEXITCODE) { exit 1 }
.venv/Scripts/python -X utf8 -u tests/risk/run_shadow.py build/continuous-model-d $modelPin
```

Two scale runs produced identical manifests and B0, B1 and B2 bytes. Run c preceded the publication guard. Run d included the guard and supplied the final parity and shadow evidence. Earlier development iterations with different generator digests were excluded. One fixed seed demonstrates reproduction only. Group holdouts, independent final evaluation, five-seed comparisons, training authorization beyond original offline synthetic development, registry promotion and policy rollout are open.

## Findings and retest

The small fixture initially had zero validation examples using pre-window sender history in the last day. The result was “1 failed, 44 passed, 2 subtests passed in 73.68s (0:01:13)”. The small test now uses seed 42 to exercise both boundaries. The scale seed and assertions stayed fixed. Mutating staged inputs, candidate bytes or adding an unlisted file gave “3 failed, 14 deselected in 19.76s”. The publisher now rechecks both inventories and digests before moving the completed directory. The risk, simulator and audit suite returned “48 passed, 2 subtests passed in 92.74s (0:01:32)”.

The initial scale comparison failed at B0 0.001 with “Mismatched elements: 7487 / 424347 (1.76%)”. The targeted Java test showed “expected: <0.03249630669731981> but was: <0.032496306697319816>”. The old negative-logit branch rounded up to the inclusive threshold. Java now uses the same sigmoid expression as the reference. Neither model bytes nor thresholds changed. Maven reported “Tests run: 46, Failures: 0, Errors: 0, Skipped: 0”. The rerun reported “PASS B0 424347 rows, scores and both operating points” and the same result for B1 and B2. Absolute tolerance stayed at 1e-14 for scores and both decision comparisons required exact equality. The original demo bundle regenerated twice at its previous digest. Its 15,361 rows and the 1,024 rule probes passed.

Independent code, Python and ML reviews passed the corrected scope. The V54 shadow run used isolated synthetic transfers. It exercised replay, tenant scope, withdrawn inputs, stale confirmation rejection and ledger checks. No payment authority, operational model promotion or release gate was granted.
