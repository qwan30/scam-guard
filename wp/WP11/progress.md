# WP11 scoped review and governance

The first integration with [WP08](../WP08/progress.md) covers part of FR-20, FR-41, FR-42, WF-02 and WF-04. The HOLD creation transaction creates the review request. The analyst reads the assigned case requests and proposes a disposition for one request version. The reviewer reads a separate inbox and proposal detail. These three GET routes extend the live OpenAPI contract to 98 operations. The historical Gate A record remains on its approved build.

The proposal binds the request, tenant, case revision, current decision, intent hash and version, reason instances, dependency epochs, author, reviewer and submitted body. The sandbox assigns the first eligible active reviewer in UUID order, excluding the payer and proposer. This deterministic selection permits reproducible role tests. Capacity-aware routing and escalation remain open.

Canonical and case-scoped mutations share request-level ETags and idempotency keys. Case aliases must match the parent before replay. A stale version or wrong proposal hash produces a durable error. Authentication and visibility are checked again on replay.

- RELEASE issues a scoped grant and queues evaluation atomically. The payer status read resumes evaluation. A successful evaluation still needs confirmation, a fresh balance and a valid grant at posting.
- DENY persists a superseding denial and issues no grant.
- REQUEST_MORE rejects the current proposal and opens a new request with the original deadline. It does not yet deliver an evidence request to a consumer.
- A shared case keeps its own revision during per-intent review. Membership resolution and request revisions change independently so another grant remains usable. A shared case still needs an explicit final disposition.

The service uses synthetic single-reason scoring. Re-evaluation with newly discovered hard risk, policy replay, registry promotion, canary, rollback, operational recovery and UI remain unaccepted. No Gate B or D decision follows from these checks.
