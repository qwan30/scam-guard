# WP09 · Deterministic investigation runtime

## Implemented boundary

The runtime boundary is a typed deterministic route plus a durable PostgreSQL
worker boundary. It freezes a tenant and case snapshot, permits only exact
source references from that snapshot, applies a hard read budget, and verifies
a recipient mismatch against authoritative fields. PostgreSQL V55 adds fenced
leases, append-only checkpoints, idempotent task keys, retry caps, RLS and
terminal immutability. `SINGLE` and `MULTI` remain explicitly abstained until a
measured model, provider and budget profile are approved.

## Evidence

`make wp09` runs fifteen tests covering a supported mismatch, a benign match,
route abstention, stale snapshots, cross-scope source rejection, the hard tool
budget, frozen nested source fields, missing-source abstention, source sequence
normalization, generic nested mapping freezing and read-budget accounting.

`pipeline.agents.PostgresInvestigationStore` calls the fenced V55 functions with
parameterized tenant context, validates typed checkpoint payloads before SQL,
and executes deterministic claim/checkpoint/finish as one durable worker path.

`tests/db/run.py` also exercises V55 clean and upgrade migrations together with
claim fencing, stale heartbeat/checkpoint rejection, snapshot-hash validation,
idempotent task replay, terminal immutability and tenant-scoped access.

`pipeline.agents.adversarial` runs six deterministic negative cases covering
inert instruction fields, cross-tenant sources, stale snapshots, missing
authoritative sources, hard read budgets and post-snapshot input mutation. The
suite passes in [the recorded run](adversarial-benchmark.json). The same
artifact records 40 AG0–AG7 trial records, five per route. Only the five AG1
records execute locally. AG0 and AG2–AG7 are explicitly `INCONCLUSIVE` because human
participants, a model provider and the required topology are not available.

## Limits

This slice does not claim Gate D. It has no LLM provider or human review UI.
Findings remain read-only advisory output and cannot change risk, policy or
ledger state. The benchmark harness is present for repeatability, but its
verdict remains `INCONCLUSIVE` until the unavailable routes and independent
assessment are supplied.
