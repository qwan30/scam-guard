# Data quality | Synthetic development eligibility

**Measured** on Python 3.12.10 with seed 52. Independent runtime line counts and SHA-256 checks matched the generated manifest for 1,000,000 attempts and 50,000 accounts. The development audit streamed the first 800,000 attempt and outcome pairs, checked exact split timestamps and IDs, and found 767,675 eligible examples. The 200,000 remaining attempts were excluded from development. The audit did not read the offline oracle.

| Partition | Attempts | Positive | Negative | Eligible | Unknown | Revoked | Late | Missing evidence |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Train | 600,000 | 11,372 | 564,308 | 575,680 | 24,319 | 1 | 15,163 | 480,007 |
| Validation | 100,000 | 1,970 | 94,048 | 96,018 | 3,982 | 0 | 2,548 | 79,970 |
| Calibration | 100,000 | 1,950 | 94,027 | 95,977 | 4,023 | 0 | 2,506 | 79,937 |

Eligible means positive or negative, with known time exactly 30 days after the event and strictly before the next partition. Unknown and revoked outcomes are excluded. Late arrivals and missing evidence overlap these categories and do not independently exclude attempts. Late means available after event time. Missing means a null evidence ID.

## Why the original windows fail

**Inferred** from the [WP03 fixture](../WP03/benchmark-fixture.json) and generator schedule. The 90-day benchmark with seed 42 recorded 255,873 eligible training examples and zero in validation and calibration. Day offsets are relative to 2025-01-01 UTC. Validation [54,63) and calibration [63,72) each last nine days. The earliest labels arrive on days 84 and 93, after their respective cutoffs of 63 and 72. Only training events before day 24 could mature by the first split.

The separate development profile uses [0,54), [84,93), [123,132) and cutoffs 84, 123, 162. Three 30-day idle periods extend the timeline to 180 days. The original benchmark CLI still rejects maturity gaps. Its historical generator hash remains accepted by the benchmark audit so the pinned WP03 world can still be checked. Regeneration changes the generator hash in metadata.

## Reproduce from the repository root

Use a fresh, access-restricted destination. Supply the trusted manifest pin below. The generation command requires only Python. The audit and tests use the existing batch and risk environment.

```powershell
$world = "D:/sg-v52-quality-private/replay"
$pin = "66801abe382a1543822bcc6d86de84a0bb0bf59f742a0eababeb21ce1bb04ecc"
python simulator/sentinel-pay-sim/generate.py --profile development-1m --seed 52 --output $world
if ($LASTEXITCODE) { throw "generation failed" }
python -m research.benchmark_audit --development "$world/development" $pin
if ($LASTEXITCODE) { throw "audit failed" }
python -m pytest -q research/test_benchmark_audit.py simulator/sentinel-pay-sim pipeline/risk/test_development.py --tb=short
```

| File | SHA-256 |
|---|---|
| generate.py | 6086b2d2e1e8a9aa614d8c1a39187a8b2ea57b348873c3f6a7e65594de1b8e95 |
| runtime/transfers.jsonl | a4f7e53856261934e9a1c91351f95f19c94a822dfc8f32add52bdcb8b9b9c3e7 |
| runtime/accounts.jsonl | acc78adad7b0c021825ac9da7afd08d435bb8a6e3d03574fd67501a1c52660f7 |
| development/attempts.jsonl | e1ff8c6925c0567c51f35a7e5c58decaee6296ada7d2a991f5977f9bc97e1042 |
| development/outcomes.jsonl | 88c49d34bcced8c8cf11c9a234d7e88fe0b879fd25ea6c28993733ee737320b8 |

Targeted test output was `17 passed, 2 subtests passed in 43.06s`. Deterministic replay was tested at reduced scale. The full profile ran once. The audit stores a set of unique development intent IDs in memory.

## Limits

Expose only the development directory to authorized fitting code. Keep the world root inaccessible. Folder separation alone cannot enforce this. The public seed allows regeneration, so independent blinded testing requires a separate protected pack. The new schedule changes recency and calendar coverage. Household overlap is possible. These counts establish synthetic label eligibility only. This run included no training, threshold selection, final outcome analysis, image rendering, lake publication or performance comparison. The original small-cohort trainer at a815ac4 rejects the new profile by design.
