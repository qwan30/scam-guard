# WP15 lite stack lifecycle evidence

Candidate branch codex/sandbox was exercised after local-stack hardening. This is synthetic local evidence. It does not close Gate B or establish pilot or real-money readiness.

## Independent review

/root/linkcore and /root/linkpy independently reviewed tests/wallet/local_stack.py and the Make targets. They initially found two high findings. The implementation was revised and both reviewers re-reviewed the revision as APPROVE.

The fixes pin PostgreSQL hostaddr to 127.0.0.1, reject status URLs outside HTTPS loopback API paths before making a request, reject certificates outside the private state directory, disable proxy environment inheritance for readiness probes, and fail closed if the database identity is missing while initialized storage remains.

## Measured run

| Step | Result |
|---|---|
| make bootstrap | PASS, prerequisite and private-key checks |
| make up | PASS, PostgreSQL 16.13, Flyway V54, Java Core and loopback TLS |
| make migrate | PASS, Flyway validated V54 |
| make seed | PASS, deterministic fixtures, authenticated /me, check/OCR/purge workers ready |
| tests/wallet/run_local_stack.py mingw32-make | PASS, consent and asynchronous Scam Check, tenant/owner isolation, explicit confirmation, single debit, receipt replay, make reconcile with 1 payment and 2 postings |
| make down | PASS, services stopped and storage retained |
| restart sequence up -> seed -> run_local_stack | PASS, preserved fixture and receipt replay after restart |

The Core rebuild in the restart sequence ran 46 Java tests with zero failures. The the bootstrap and lifecycle regression suite recorded 14 passed tests and one Testcontainers deprecation warning.

## Scope and limits

The run uses only the pinned synthetic fixture and local decoder. It covers the lite lifecycle and a bounded business journey. It does not prove WP03-WP15 completion, Gate B-E passage, benchmark maturity, accessibility or usability, full agent/provider operation, production telemetry, or real-money or pilot readiness. The service was left stopped after evidence collection.
