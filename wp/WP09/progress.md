# WP09 · Deterministic investigation runtime

## Implemented boundary

The first runtime slice is a typed deterministic route. It freezes a tenant and
case snapshot, permits only exact source references from that snapshot, applies
a hard read budget, and verifies a recipient mismatch against authoritative
fields. `SINGLE` and `MULTI` remain explicitly abstained until a measured model,
provider and budget profile are approved.

## Evidence

`make wp09` runs eleven tests covering a supported mismatch, a benign match,
route abstention, stale snapshots, cross-scope source rejection, the hard tool
budget, frozen nested source fields, missing-source abstention, source sequence
normalization, generic nested mapping freezing and read-budget accounting.

## Limits

This slice does not claim Gate D. It has no LLM provider, persistent worker
lease, checkpoint store, human review UI, or AG0–AG7 benchmark. Findings remain
read-only advisory output and cannot change risk, policy or ledger state.
