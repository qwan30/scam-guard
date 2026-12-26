# WP10 · Protect sandbox

Run from the repository root with Python 3.12, the root dependencies, Java 21, Maven, Docker and Chrome. Use the project virtual environment.

```text
mvn -B -ntp -f services/core/pom.xml clean package
mvn -B -ntp -f tests/db/pom.xml org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy-dependencies
uv pip install -r services/protect/requirements-test.txt
python tests/wallet/demo_protect.py
```

Use the one-time link in a private browser window on the same machine. Keep the terminal open. Enter `proof` in the terminal only when the synthetic step-up challenge appears and enter the returned code within one minute. Use `quit` to stop and dispose of the fixture. The database proof issuer belongs only to the test harness. The [gateway](../../services/protect/server.py) has no database credentials.

## Scope and checks

The first wallet and eight recipients are the synthetic fixtures in tests/wallet/seed.sql. Display aliases identify fixtures only. The default journey requires no uploads. The page uses native HTML and JavaScript to keep the local runtime independent of an external build or asset service. Core supplies allowed actions, authoritative state and receipts. The gateway keeps the bearer token, nonce, completion IDs, transfer commands and idempotency keys off the page. A single user and active transfer are held in process memory. Reload works only while the gateway and session remain alive. Run on an isolated trusted development machine because HTTP cookies on loopback are shared across ports. Do not use real data.

Run `python tests/wallet/run_protect.py` for the [Chrome integration drill](browser-run.txt) and `python -m pytest -q services/protect/test_server.py` for stored creation-error recovery. The browser test covers FR-04 and parts of WF-02 and NFR-12 at 375 × 812. It uses a disposable Core and PostgreSQL, an external synthetic proof and a deliberate K4 write failure. It verifies four posted payments across eight intents and observes a lost confirmation response after Core posts. It checks that double-clicking a warning does not post and that reevaluation keeps its command through a 30-second lease.

Review found an accidental double-click confirmation, stale step-up wording, missing independent verification guidance, discarded reevaluation keys and repeated creation errors. The UI delays enabling confirmation for 650 ms and ignores repeated clicks and held keys. The gateway looks up returned operation references and retains keys while evaluation is pending. The two stored-error cases use mocked HTTP responses.

Remaining work includes persistent identity and history, integration with verified recipient data, voluntary evidence, Scam Check, review requests, appeals, reports, deletion, notifications, full keyboard and screen reader checks and consented usability evaluation. This drill does not close WP10 or any release gate.
Independent gateway, Python and JavaScript re-reviews passed. Evidence review matched eight file hashes, five browser PASS lines and Flyway V40. The two mocked creation-error tests ran separately.

## Held transfer follow-up (FR-36, FR-41)

[Chrome and Core drill](../WP10/review-run.txt) uses separate assigned analyst and reviewer sessions via the case API. The payer refreshes and reloads after denial or release. Release still requires explicit confirmation. The gateway remembers a previously observed hold only for explanatory text during the active session. Core controls every available action. Staff roles are provisioned by the fixture. Reports, appeals and notifications remain open.
Independent Python, JavaScript and integration reviews passed for this drill. Evidence review matched 11 hashes and seven PASS lines. Two gateway unit tests also passed separately.
