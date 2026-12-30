# WP15 independent review record

## Review loop

1. Implemented the persistent lite lifecycle and test harness.
2. Independent code and security review found PostgreSQL address override risk and mutable readiness URL/certificate trust.
3. Corrected the issues and added fail-closed handling for stale storage markers.
4. Re-ran formatting, bootstrap tests, full lifecycle, restart, synthetic payment and reconciliation.
5. Independent re-review returned APPROVE.

## Evidence

- 14 passed, 1 warning from tests/wallet/test_local_bootstrap.py.
- PASS consent, asynchronous check, withdrawal and filtered receipt.
- PASS tenant and owner isolation, explicit confirmation, single debit and receipt recovered.
- PASS make reconcile Core 1 payment 2 postings, zero discrepancies.
- Restart run passed make down, make up, make seed, and the same harness.
- Final make down passed.
- The URL-port regression rejected a mismatched loopback endpoint before any network probe.

The warning is the existing Testcontainers deprecation warning. No external provider, real user data, pilot, or production deployment was used.
