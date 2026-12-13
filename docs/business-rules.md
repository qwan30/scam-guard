# Business rules at the contract boundary

This reading guide derives from §12, A1–A3 and [the sandbox decisions](adr/README.md). The machine-readable sources are [commands](../contracts/state-machines/transitions.yaml), [HTTP operations](../contracts/openapi/openapi.yaml) and [the decision envelope](../contracts/model-schemas/decision-envelope.schema.json).

| Outcome | Permitted next effect | Rejection or recovery |
|---|---|---|
| ALLOW | Normal confirmation for the exact current intent | Fail closed on stale epoch, expired deadline, wrong owner or insufficient funds |
| WARN | Record one warning acknowledgement before normal confirmation | Acknowledgement cannot post. Recheck visibility on a lost reply |
| STEP_UP | Complete the required identity or contextual check before normal confirmation | Never reuse a response on a different intent |
| HOLD | Open a durable review and retain the original deadline | Approval triggers fresh evaluation within the granted scope. No automatic posting |
| DENY | Preserve a terminal decision. Offer an independent appeal where eligible | No posting or reopening of the original transfer |
| Missing authority or dependency | Persist an explicit null action when possible | If persistence is uncertain use 503 and read authoritative state before retry |

A degraded action requires an approved bounded fallback. Do not interpret service failure as fraud. Never set a ledger balance directly. Rebinding evidence invalidates the decision and authorization together. A report is a lead. Only versioned case links associate it with cases. See [traceability](traceability.csv) for owners and later end-to-end tests.
