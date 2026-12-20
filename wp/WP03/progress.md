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
