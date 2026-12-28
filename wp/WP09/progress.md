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

## Limits

This slice does not claim Gate D. It has no LLM provider, human review UI, or
AG0–AG7 benchmark. Findings remain read-only advisory output and cannot change
risk, policy or ledger state.
