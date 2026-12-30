# Dependency release gate

Use this procedure for every sandbox release candidate. The gate covers the complete checked-in source tree and fails closed for an unresolved advisory.

## Procedure

1. Run `python scripts/dependency_gate.py` from the repository root.
2. For each finding, prefer an upgrade or removal. If the affected package must remain, document the isolated runtime boundary and the input controls before requesting an exception.
3. An accepted exception must include `owner`, `mitigation`, `expires`, `recheck_after` and `last_scan` in `docs/dependency-policy.json`. The owner is accountable for the expiry and the next review.
4. Run the same full-source scan after changing a dependency or policy entry. Record the scan date only after the command completes.
5. Run `python gate_a.py` from a clean committed checkout. A blocked finding, missing policy field, stale exception or dirty checkout prevents release.

The policy dates are ordered. `last_scan` cannot be in the future, `recheck_after` cannot precede `last_scan`, and `expires` cannot precede `recheck_after`.

## Decision rules

- `blocked`, `unclassified` and expired entries fail the release.
- A mitigation description does not replace an owner or a re-scan.
- Do not mark the release manifest ready while any finding remains blocked.
- Keep the scanner output and policy diff with the release evidence.
- A manifest may be marked `ready` only after every listed operation has status `pass` and all deployment bindings are concrete.
