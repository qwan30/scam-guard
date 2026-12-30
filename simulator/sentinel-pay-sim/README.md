# SentinelPaySim

Use Python 3.12 from this directory. Choose a fresh private destination for every run. The JSONL generator needs only the standard library. To include PNGs install the local requirements and specify a Vietnamese TrueType font.

```powershell
python -m unittest
python generate.py --output build/dev --seed 42
python -m pip install -r requirements.txt
python generate.py --profile benchmark --seed 42 --output build/benchmark --font C:/Windows/Fonts/arial.ttf
```

Mount only `runtime/` for ingestion. Keep the root inaccessible to model and analyst accounts. The operator must enforce this via mount and ACL configuration. The generator separates directories but cannot grant or attest infrastructure isolation. The evidence service alone consumes `evidence/` under its own consent checks. The evaluator alone uses `offline/` for the oracle, challenge scripts, generation settings and checksums. Do not expose future partitions to training. A runtime file contains the entire synthetic timeline and requires time and availability filtering before use.

## Data card

Original synthetic sandbox attempts only. No external rows, identities or live addresses. The dev, benchmark and stress profiles request 20k, 1M and 5M attempts. Stress requires enough disk and memory for the distinct pair set. Account and household sizes, merchant count, base positive probability and missingness are CLI inputs. UTC starts 2025-01-01. Each month starts with elevated recurring activity. New senders enter on days 36 and 72. Devices can be shared. The hub and small cluster are artificial. The simulator models attempts only. It provides no evidence that Core posted or blocked funds.

The oracle samples outcomes with higher weights for certain clues and network membership. The prevalence option sets the base probability, not the observed fraction. A sample is unknown when unconfirmed, disputed or cancelled. A retracted label is revoked. Use only positive and negative samples mature at the cutoff under the 30-day synthetic horizon. These labels exercise joins and evaluation code. They cannot validate real fraud rates or effectiveness. The 60/10/10/20 chronological split separates template families. Returning households may span partitions. Use a separate household holdout and independent pack for generalization.

Missingness is sampled before outcome assignment. A few scripted evidence challenges force availability unless fully disabled. Inert Vietnamese text uses twelve message families. The PNG option samples up to 2,200 items across the timeline. Pin the font hash and rendering environment when comparing image digests. Scripts describe actions for a sandbox runner. Duplicate, malformed, stale and outage actions are separate from the valid canonical batch. Their inclusion does not prove runtime behavior.

## Development training export

Use `--maturity-gaps` with the dev profile only. This inserts 30 idle days before each new split so every confirmed label in a preceding split has matured before the next evaluation. It changes recency features and calendar coverage. Do not substitute it for the 90-day benchmark. Only mount the resulting development directory for fitting. It includes 16,000 pre-final attempts and their minimal outcomes. The generator seed stays in offline metadata. The reproducible dev world cannot serve as a blinded final test.

For a separate million-attempt development world, use `--profile development-1m`. This automatically inserts the same idle periods and exports 600,000 training, 100,000 validation and 100,000 calibration attempts under `development-gaps-1m-v1`. The remaining 200,000 attempts are absent from this export. Use the [development audit and pinned example](../../wp/validation/data.md) to check eligibility. Keep the small development trainer's profile and size checks intact unless it explicitly supports the larger cohort.

## Paced lab playback

From the repository root with the batch dependencies installed, use the following command on the synthetic runtime directory. Pass the runtime manifest SHA-256 from a trusted generation record.

```powershell
python -m pipeline.batch.playback build/dev/runtime --manifest-sha256 $pin --rate 5000
```

Send binary standard output to an isolated lab consumer. Use a byte-preserving pipe or subprocess capture for digest comparisons. Standard error carries the completion report. A nonzero exit or missing completion report means discard the partial run and restart under a fresh scope. The CLI uses local temporary disk for validated Parquet and the ordered SQLite queue. It reads no oracle or scenario files. Keep the private generator root unmounted.

The scheduler targets an average number of attempts per second after validation. It catches up after delays and preserves the raw transfer lines, including duplicates. Availability time sets ordering, with original line number breaking ties. Arrival pacing does not change the simulated timestamps. This local simulator tool does not grant dataset rights. Use the signed registry for released datasets and the authorized broker relay for Core events.

## Continuous development history

[continuous.py](continuous.py) generates a separate 162-day development cohort. See [commands and limitations](../../wp/WP13/continuous.md). Only runtime contains the transfer and account export. Keep the parent directory and its seed and labels private. It contains no final evaluation cohort. The 90-day workload and the original CPU demo are unchanged.
