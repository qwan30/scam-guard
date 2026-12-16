# WP01 · Architecture decision record

**Approved for the sandbox on 2026-12-16.** The user approved the sandbox ADRs and K1–K7, including ADR-024–030, assigned-analyst access to full decisions, and owner-only deletion receipts with safe exception codes. The approved contract build is `9da883df80b92c68ca2b9f05aacfb99860aa1368`. This decision grants no live payment, provider or pilot access.

The active [specification](../../SPEC.md) defines product and safety requirements. This register records sandbox choices for A13. The governance record is [release-gates.md](../release-gates.md). Responsible reviewers are Product and Risk for 001/012/013/023, Core and Security for 002–004/015–017/024–029, Data and ML for 005–007/010/014/018/019, Investigation for 008/009/011/020, and Evaluation and SRE for 021/022/030. These assignments do not imply personal signatures. Verification references identify acceptance work, including later gates. Performance targets and model selection remain hypotheses until measured.

## Decision register

The approved WP01 register below remains historical. [ADR-031](031-assessment-id.md) records a separate post-Alpha schema correction and compatibility checks for the sandbox.

| ADR | Context and selected approach | Verification and response if invalidated |
|---|---|---|
| ADR-001 | Authorized scams can pass authentication. Separate APP scenarios and independent truth from generic fraud labels. | WP03/13 audit truth provenance. Quarantine contaminated worlds. |
| ADR-002 | Remote scoring can time out. Keep the payment decision in Core, run investigation asynchronously and require a bounded fallback. | K4, RC-T01/07. Disable fallback and persist retry where possible. |
| ADR-003 | Cross-domain posting needs one transaction. Use a modular Core with separate advisory and worker processes. | Gate B transaction tests before any service split. Restore the local boundary if a split loses atomicity. |
| ADR-004 | At-least-once transport can repeat an effect. Persist operation, posting, receipt and outbox together. | RC-T02/03/08. Stop writes and reconcile before replay. |
| ADR-005 | Graph edges arrive late. Join by availability and event time at the decision cutoff. | Gate C leakage probes. Drop affected features and replay. |
| ADR-006 | Candidate gains can reflect tuning or self-approval. Require calibration, a compatible digest and independent approval. | K3 and C. Activate a prior compatible digest under a fresh epoch. |
| ADR-007 | Evidence may be hostile or out of scope. Require consent, scan and redact within a private gateway. | K2, RC-T06. Revoke access and enqueue purge. |
| ADR-008 | Agent output can amplify a wrong lead. A central controller budgets work and compares against deterministic and strong single-agent routes. | Gate D. Disable candidate and retain manual review. |
| ADR-009 | Shared graph traversal can reveal another tenant. Scope every hop. Only isolated synthetic networks can be shared. | RC-T04. Disable traversal and rebuild scoped indexes. |
| ADR-010 | Deletion can leave derivatives. Track each impact, model invalidation and the backup horizon separately. | K6, RC-T06. Block restore and reopen incomplete work. |
| ADR-011 | Grouping can hide individual cases. Preserve versioned membership, evidence links and bounded queries. | RC-T09 and D. Rebuild the queue from member links. |
| ADR-012 | Alerts compete for human capacity. Compare at matched intervention and review budgets. | H-UX/H-OPS. Retain the baseline when friction breaches the bound. |
| ADR-013 | A simulated host owns payment authority. Offer a shadow assessment and unverified outcome channel. | K1 and E. Revoke the client and stop ingestion. |
| ADR-014 | Identity or evidence may change during evaluation. Bind immutable revisions, canonical identity and ownership epochs. | K2, RC-T05. Invalidate stale grants and reevaluate. |
| ADR-015 | Funds change during review. Recheck balance and fences in the commit transaction without reserving funds. | RC-T13. Invalidate authorization and return a safe retry. |
| ADR-016 | A release is bounded to one held intent. Require a distinct reviewer and fresh evaluation. Appeals create new work. | B/D. Expire the grant and preserve terminal history. |
| ADR-017 | A provider timeout leaves outcome unknown. Reconcile before any approved compensating posting. | B/E. Fence conflicting writes until resolved. |
| ADR-018 | Selective labels bias evaluation. Retain lineage, maturity and independent test splits. | C. Rebuild invalid splits and retract affected metrics. |
| ADR-019 | A weak baseline overstates graph value. Compare B3a and cached B4a before a justified B4b. | H-EFF. Retain the best eligible baseline under equal budgets. |
| ADR-020 | Parallel agents can multiply cost. Enforce a global budget and a typed verifier. LangGraph remains a candidate. | RC-T10 and D. Revert to deterministic investigation. |
| ADR-021 | Automated task scores cannot establish human productivity. Run L1–L7 and separate proxy and human outcomes. | RC-T15. Withdraw unsupported claims. |
| ADR-022 | Shared load and recovery can break service targets. Map 22 NFRs to owners, test windows and recovery actions. | A5, RC-T12. Isolate load and rerun recovery. |
| ADR-023 | Provider rights and real payment access are unconfirmed. Restrict Alpha to synthetic inputs and generated credentials. | Separate pilot review. Revoke adapters if rights are unclear. |
| ADR-024 | A missing action must be distinguishable from a null result. Require a closed envelope, status matrix, canonical digest, controls, scope and authority. | RC-T01, K4. Reject incompatible versions and retain the last compatible reader. |
| ADR-025 | Mutable balances can diverge. Derive transactional snapshots from entries, with one contiguous sequence per account. Use composite tenant keys. | RC-T02/08/09, K7. Freeze writes and reconstruct from postings. |
| ADR-026 | A lost reply must preserve the original receipt. Bind fingerprint, operation scope, If-Match and identity. Return RFC 9457 on transport or command failure. | RC-T03/07, K5. Disable unsafe retries and resolve by authoritative GET. |
| ADR-027 | Seed tables omit worker and subresource behavior. Require an explicit independent operation list, state matrix, typed guard facts and ordered locks. | RC-T05, K2/3/7. Disable an unbound adapter until regenerated and verified. |
| ADR-028 | A cached object, agent run or backup can bypass current access. Recheck tenant, scope and epoch at read and publication, including after restore. | RC-T04/06, K1/6. Quarantine stale data until journal and proof checks pass. |
| ADR-029 | Replays can change audit history. Restrict audit mutation to controlled expiry with tombstones, preserve event identity and park gaps. No tamper-proof claim. | RC-T08/12. Pause the consumer and replay from a verified cursor. |
| ADR-030 | Post-hoc exclusions invalidate results. Freeze workload separately from outcomes. Include failures and unit costs, require paired evaluation and report unknowns. | A5, RC-T14–16. Invalidate the run and preregister a replacement. |

## P0 conflict log

These choices replace the ambiguous alternatives in the archived source. Each row ties the adopted rule to a concrete negative test. Contract changes require an amended ADR, new source hash and complete rerun.

| ID | Sandbox resolution | Evidence |
|---|---|---|
| K1 | Internal mTLS only for Risk. Only assigned analysts see full decisions. A scoped OAuth host receives PartnerDecision. | tests/api/run.py checks principal separation. tests/decision rejects raw internal fields. |
| K2 | Separate G10 binding and G11 revocation. Both invalidate prior authority and increment the revision. Preserve HELD deadline. Only revoke requests deletion. | test_rebinding_and_deletion and test_ledger_interleavings |
| K3 | SHADOW → APPROVED → CANARY, then activate a compatible approved checksum. Rollback creates a new activation and epoch. | test_canonical_seed_and_k2_k3 plus guard matrix for every entry and rollback |
| K4 | Approved fallback returns an actionable DEGRADED result. Persisted technical outcomes carry explicit null. No persisted outcome returns 503 and requires lookup. | test_failure_injection and the shared decision vectors |
| K5 | Warning acknowledgement binds the decision, hash, nonce, expiry and revision. Replay is scoped. Normal confirmation remains mandatory. | test_warn_ack_never_posts_or_overrides_current_scope and HTTP schema rejection |
| K6 | The owner retains the receipt after evidence access ends. PARTIAL exposes PURGE_PENDING, BLOCKED exposes REVIEW_REQUIRED and COMPLETED_ONLINE exposes BACKUP_PENDING with the earliest eligible completion time. Never return private reasons, exception IDs or content. | test_deletion_exception_metadata_is_safe, test_cross_store_denials_and_restore, tests/db/fences.sql |
| K7 | Pin independent HTTP and internal operation inventories. Use tenant-leading history indexes with creation time and unique ID for ties. | test_exhaustive_bindings and tests/db/checks.sql |
