# SentinelPaySim

Use Python 3.12 from this directory. Choose a fresh private destination for every run. The JSONL generator needs only the standard library. To include PNGs install the local requirements and specify a Vietnamese TrueType font.

```powershell
python -m unittest
python generate.py --output build/dev --seed 42
python -m pip install -r requirements.txt
python generate.py --profile benchmark --seed 42 --output build/benchmark --font C:/Windows/Fonts/arial.ttf
```

Mount only `runtime/` for ingestion. Keep the root inaccessible to model and analyst accounts. The operator must enforce this via mount and ACL configuration. The generator separates directories but cannot grant or attest infrastructure isolation. The evidence service alone consumes `evidence/` under its own consent checks. The evaluator alone uses `offline/` for the oracle, challenge scripts, generation settings and checksums. Do not expose future partitions to training. A runtime file contains synthetic history across all 90 days and requires time and availability filtering before use.

## Data card

Original synthetic sandbox attempts only. No external rows, identities or live addresses. The dev, benchmark and stress profiles request 20k, 1M and 5M attempts. Stress requires enough disk and memory for the distinct pair set. Account and household sizes, merchant count, base positive probability and missingness are CLI inputs. UTC starts 2025-01-01. Each month starts with elevated recurring activity. New senders enter on days 36 and 72. Devices can be shared. The hub and small cluster are artificial. The simulator models attempts only. It provides no evidence that Core posted or blocked funds.

The oracle samples outcomes with higher weights for certain clues and network membership. The prevalence option sets the base probability, not the observed fraction. A sample is unknown when unconfirmed, disputed or cancelled. A retracted label is revoked. Use only positive and negative samples mature at the cutoff under the 30-day synthetic horizon. These labels exercise joins and evaluation code. They cannot validate real fraud rates or effectiveness. The 60/10/10/20 chronological split separates template families. Returning households may span partitions. Use a separate household holdout and independent pack for generalization.

Missingness is sampled before outcome assignment. A few scripted evidence challenges force availability unless fully disabled. Inert Vietnamese text uses twelve message families. The PNG option samples up to 2,200 items across the timeline. Pin the font hash and rendering environment when comparing image digests. Scripts describe actions for a sandbox runner. Duplicate, malformed, stale and outage actions are separate from the valid canonical batch. Their inclusion does not prove runtime behavior.

## Development training export

Use `--maturity-gaps` with the dev profile only. This inserts 30 idle days before each new split so every confirmed label in a preceding split has matured before the next evaluation. It changes recency features and calendar coverage. Do not substitute it for the 90-day benchmark. Only mount the resulting development directory for fitting. It includes 16,000 pre-final attempts and their minimal outcomes. The generator seed stays in offline metadata. The reproducible dev world cannot serve as a blinded final test.
