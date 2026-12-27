# WP03 integration log

## 2026-12-16 · In progress on codex/sandbox from 8e42b96

This record tracks development checks. Gate A remains on 9da883df. No Gate B or C decision is attached to this working tree.

| Trace | Check and finding | Remaining work |
|---|---|---|
| FR-22 | Independent review reproduced an already known recipient and a shared device with only one user. Reserved a new pair and established prior use by another sender. Both parameter regressions passed independent re-review. | Replay speeds, regenerated benchmark and service execution of challenges |
| WP03 | Independent review changed the released count to 900 and version to wrong. Reproduced false acceptance. Regenerating the report from approved bytes now rejects changes. Re-review passed on 20k rows. | Source registry, operator authorization, quarantine recovery, distribution checks and downstream lineage |
| QA-B07 | Exact Redis and offline integer comparisons cover the 24-hour boundary, late availability, duplicate, revocation, tenant scope and a value above 2^53. Parquet roundtrip verified separately. Review found inconsistent rejection of conflicting older revisions. The new regression failed before tracking every visible revision and passed in both orders after the change. Independent re-review confirmed rejection across all six permutations. | Stream ingestion, cache freshness and expanded feature set |
| WP02 / WP03 | The wallet journal assertion failed on the original producer. Intent events now partition by tenant and payer. The transfer remains the aggregate. Full PostgreSQL wallet rerun and independent re-review passed on the diff committed as db37959. | Broker integration and replay privilege checks |
| WP03 / WP13 | Held-out challenge generation and tamper checks passed independent review within generator scope. | Evaluator isolation, split checks and single-use controls |

The dev run used seed 42 after both scenario fixes. Its runtime manifest SHA-256 was 672f8a13f71e9e6e554470f0d8a476daf4a9dc207e020acec2393ee5a6fb9f94. Local publication dev2 produced manifest e204c7056cc0093569a188ebeeb0a12cb4f69510acc541c29cc9108517cf7fa6. The feature reader decoded 20,000 attempts. This local fixture used a grant constructed from generated data to exercise the reader. Source-owner authorization remains open.

See [local checks](checks.txt). Repeat with Python 3.12, the batch and features requirements, pytest and Docker. Use the repository wallet environment for make wp02. These results precede integrated candidate verification.

## Signed registry re-review at bf45f39

Independent Python review passed after binding withdrawal to the exact release ticket. A different signed ticket for the same dataset version returns version_conflict without changing the release or its history. The matching withdrawal prevents subsequent release and resolution. Both runs of python -m pytest -q pipeline/batch/test_registry.py passed all five tests. This verifies local synthetic authorization behavior only. Downstream consumers, cached artifacts, replay and lineage still need integrated revocation checks.

## NFR-09 shared registry and offline lineage

Registry.ingest verifies a signed release and attaches source and release parents to each row under the same write lock. Withdrawal invalidates the release and enqueues correction in the registry transaction. Pending corrections block current reads and derivation for the tenant until the worker drains the queue. The restart test follows dependencies through feature, dataset and model nodes. An injected queue write failure rolls back both registry and lineage changes.

Review reproduced a stale direct import after withdrawal before first ingest. The loader now checks the ticket, report digest and released state. Event derivation cannot recreate a reserved batch row. Concurrent import and withdrawal leave no current row. See [operating constraints](../../pipeline/lineage/README.md). Existing standalone stores and external caches are outside this transaction. No online commit fencing or latency result follows from these tests.

- python -X utf8 -m pytest -q pipeline/batch pipeline/lineage passed 20 tests including rollback, restart, race and stale import.
- ruff check and ruff format --check passed for both directories. Python review independently reran the tests.
- python -X utf8 -m alpha.inventory passed.
- Independent code and Python re-reviews passed after both guards.

## FR-10 and NFR-09 signed synthetic replay cache

[Replay operations](../../pipeline/features/README.md) documents the required private standalone Redis service with noeviction and authenticated operator boundary. Replay reads check the signed grant and lineage before and after cache access. The 24-hour attempted count and VND sum use the offline cutoff rules. A missing or corrupted payload is unavailable. Replay and live feature keys remain separate.

Both reviewers found that interruption between SET and pin publication could leave withdrawn data inaccessible but undiscoverable by cleanup. Durable pins now precede SET. The Redis deletion script blocks delayed writes through approval expiry. Independent code and Python re-reviews passed under the documented assumptions. The Python reviewer also reran four live replay cases.

- python -X utf8 -m pytest -q pipeline/batch pipeline/features pipeline/lineage passed 27 tests in 23.08 seconds with disposable Redis. Cases include withdrawal during read and first write, purge during rebuild, lost write response, restart and failed delete retry.
- ruff check and ruff format --check passed on the three directories. python -X utf8 -m alpha.inventory passed.
- The drill used synthetic data. It did not test Redis storage rollback, continuous cleanup scheduling, external cache replicas, live event freshness, or Core commit fencing.

## FR-46 Kafka checkpoint and availability

The [V29 integration results](stream-v29.txt) distinguish the broker failure drill with reduced DDL from the full Core HTTP posting and replay ACL check. The first simulates a consumer interruption after inbox persistence but before offset commit. Rejoining the group processes the unconfirmed position again without doubling account movement. The relay also replays only available events. A duplicate JSON field in the ledger payload is quarantined. Both independent Python and code reviews passed after inspecting the diff and broker drill output. Ruff and inventory checks passed.

The Core run covered nine events across five topics with dedicated live and replay principals. This confirms behavior for a private single-tenant broker. Sustained throughput, cross-broker recovery and multi-tenant routing remain unverified.

## FR-22 paced simulator playback

Two independent dev generations at seed 42 produced identical runtime, ordered attempt and offline oracle hashes. The [run record](playback.txt) covers 20,000 attempts per run at two requested rates, 5,000 and 20,000 per second. The tests compare every emitted byte against the independently sorted transfer lines. The CLI validates the full input before emitting and uses a disk queue ordered by availability and line number. The offline oracle is read only by the evaluator test. Both independent reviews passed. Python review reran both tests. Ruff and inventory passed.

These timings cover local output after validation. They exclude Kafka, Core and consumer processing. Benchmark regeneration and challenge execution remain open.

## FR-46 and NFR-11 synthetic scale fixture

[Audit results](benchmark-fixture.json) cover seed 42 on d97643c with Python 3.12, Pillow 13.0.0 and PyArrow 26.0.1. The 90-day fixture has 1,000,000 attempts, 50,000 accounts and 2,200 synthetic images. Batch normalization reported zero duplicate attempts. The audit counted 24,828 late arrivals and 800,288 attempts without evidence. Checks include inventory digests, Parquet row counts, event schedule, split boundaries, oracle alignment and consent-linked evidence references. Image content quality was not assessed.

Only 255,873 training outcomes are confirmed and mature before validation. The two nine-day windows each end before any of their 30-day outcomes mature. Do not tune or calibrate against this fixture at those boundaries. Keep this scale input separate from later model evaluation with a frozen maturation schedule. No scores, final metrics, approved dataset release or sustained throughput claim follows from this run.

Independent review identified duplicate JSON keys and a gap between hashing and parsing. The revised audit checks the parsed bytes and passed the full run again. Both independent re-reviews passed. The Python reviewer reran the regression test. Use private local build directories. Never mount the offline tree in a scoring service.

Reproduce from the repo root with a fresh output directory and the same local font. The local Grant reproduces batch validation without conferring release rights.

```powershell
.venv/Scripts/python -X utf8 simulator/sentinel-pay-sim/generate.py --profile benchmark --seed 42 --output build/benchmark-d97643c --font C:/Windows/Fonts/arial.ttf
@'
from pathlib import Path
from pipeline.batch.publish import Grant,publish,digest,decode
p=Path("build/benchmark-d97643c/runtime")
m=p/"manifest.json"
grant=Grant(decode(m.read_bytes())["tenant_id"],"benchmark1",digest(m))
snapshot=publish(p,Path("build/benchmark-lake"),grant)
print(snapshot,digest(snapshot/"manifest.json"))
'@ | .venv/Scripts/python -X utf8 -
.venv/Scripts/python -X utf8 -m research.benchmark_audit build/benchmark-d97643c d9df511c18812b25f714c49798459c2f198fa5bc436203c2d2293cdebadd4e7c build/benchmark-lake/published/sentinel/a2af2ff2-e191-4220-a2b9-d3a35871d0ea/benchmark1 d3ffcf528c54386f983681b891ca2e2a4ea2e55cb470fdcb1d9add1e46aa8b2d
.venv/Scripts/python -X utf8 -m pytest -q research/test_benchmark_audit.py
```

## Financial projection recovery

The [WP12 recovery drill](../WP12/redelivery-run.txt) exercises live same-ID delivery after lost history, duplicate sends and quarantine exclusion. The live relay selects missing published financial events. The projection consumer retains responsibility for inbox writes. Isolated replay cannot repair the live inbox. See the [procedure and limitations](../../pipeline/stream/README.md#recover-missing-financial-events).

## Scoped live quarantine release

The [financial redrive drill](../WP12/redrive-run.txt) exercises approved Kafka delivery with the original event identity, rollback before dispatch commit, consumer deduplication and confirmation. The [operator procedure](../../pipeline/stream/README.md#owner-approved-financial-redrive) covers the two live financial topics. Malformed or unidentified records remain quarantined.

The [committed offset drill](../WP12/offset-run.txt) covers a missing local record after Kafka group advancement. Recovery requires another owner decision while preserving the original event identity.

### FR-37 · Recipient event replay

The [V53 run](../WP04/payee-v53-run.txt) compared 30 full envelopes on eight topics, including seven unique recipient verification events containing only a resource reference and RECORDED. The first run stopped at “assert snapshot(w) == original”. The cause remains unknown. The diagnostic rerun passed. The final check reads 15 tenant tables in one SQL statement to avoid mixing observation times, compares ordered row digests and reports only changed table names, scope and round. Live delivery and two isolated replay rounds passed with an empty DLQ and unchanged digests. Independent code and Python re-reviews passed. This does not establish arrival ordering, availability or throughput.

## A9.3 data quality and lineage

Run `make benchmark-data` with the Python and batch requirements, or `mingw32-make -s benchmark-data PYTHON=.venv/Scripts/python.exe` on Windows. First reproduce or restore both pinned directories from the archive instructions above. Missing inputs block the command. Keep this historical synthetic world separate from blinded evaluation. Only the development archive with previously inspected labels is read.

The [measured report](benchmark-data.json) matches the source committed as b639ac7. The local runs began after the last edits to these files and before committing. The CLI emits the input and release hashes. It does not attest to a clean candidate. Its successful exit covers DQ and lineage checks. The explicit scale_maturity field is BLOCKED. Never use this archive for fitting or count this as Gate C. See the [separate 162-day development run](../WP13/continuous.md).

FR-22 and FR-46 remain in progress. Each of the million raw transfers was checked against the exact origin fingerprint, source line, intent, day, timestamps, identities and normalized Parquet values. Account files were compared separately. A fresh 20,000-attempt synthetic replay used an ephemeral test owner, an operator grant limited to replay, a corrupt batch quarantined for Data Engineering, corrected retry, signature checks and two ingestions. The 40,000 edges connect source and release to each row. One source correction invalidated its row and a derived feature reference after reopening SQLite. Another row remained available until signed withdrawal. The worker then completed invalidation for the entire fixture. This checks registry behavior and local lineage. It issues no actual training rights and does not measure deletion from external stores.

Initial command failure was “mingw32-make: *** No rule to make target 'benchmark-data'.  Stop.” Review reproduced acceptance of boolean versions, an injected source line and inconsistent source manifests. Four regression probes returned “4 failed, 7 deselected in 1.45s”. A stalled queue gave “1 failed, 11 deselected in 13.44s” because blocked reads alone could look like completed correction. After strict schema, raw provenance, queue and explicit row-state checks, batch, lineage and audit tests returned “35 passed in 38.57s”. Independent code and Python reviewers confirmed the final report including “"verified_transfer_links": 1000000” and “"revoked_rows": 20000”.
