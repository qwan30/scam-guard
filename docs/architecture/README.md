# Sandbox boundaries

This view derives from SPEC §12–18. [ADRs](../adr/README.md) record the adopted options. Only the contracts, test harnesses and migrations execute at A.

```mermaid
flowchart LR
    Consumer -->|intent and controls| Core
    Host -->|scoped assessment| Gateway
    Gateway -->|advisory only| Host
    Gateway --> Core
    Core -->|scoped snapshot| Risk
    Risk -->|advice| Core
    Core -->|one commit| PG[(PostgreSQL)]
    PG --> Outbox --> Relay
    Relay --> Projection
    Relay --> Worker
    Worker -->|verified findings| Reviewer
    Reviewer -->|scoped proposal| Core
    Journal[(Deletion journal)] --> Restore
    Restore -->|verify in isolation| PG
```

The host owns its settlement. Only Core can decide for the simulated wallet. It persists an intent and claim before evaluation. Release database locks during remote calls. Validate revision, deadline, grant, balances and authority epochs in the final transaction. Write entries, snapshots, outbox and claim result together. Reconcile unknown outcomes before compensating. A worker cannot confirm a transfer.

**Change control.** Follow [the index](../contract-index.json) to the section, schema digest, migration version and test. Validate both sides of an optional-field change. For a breaking revision dual-publish, deduplicate by occurrence, compare replay watermarks and retire the old reader only after all consumers acknowledge. If verification fails, fence writes, retain the old reader, and isolate a restore behind the deletion journal.
