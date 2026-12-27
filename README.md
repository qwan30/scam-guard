# ScamGuard AI · Sentinel

WP01 defines the sandbox contract between a simulated payment host, Core, Risk and the investigation and evaluation tools. [SPEC.md](SPEC.md) is the active edition. The original sources and [delivery plan](docs/plan/README.md) remain under docs.

Follow [the gate record](docs/release-gates.md), [implementation status](docs/implementation-status.md), [decisions](docs/adr/README.md) and [traceability](docs/traceability.csv). The [contract index](docs/contract-index.json) binds the specification commit and file digests to the owning work packages.

## Run Contract Alpha

Use a full Git checkout with Python 3.12.10, Node 22.21.0 and npm, JDK 21, Maven 3.9.9, Docker with Linux containers, Gitleaks 8.30.1 and OSV-Scanner 2.7.1 on PATH. Dependencies and advisory queries require network access. The tests use generated credentials, synthetic data and a temporary PostgreSQL 16.13 container bound to a random loopback port. No provider key or customer data is needed.

```powershell
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python gate_a.py
```

On Windows use `git clone --config core.longpaths=true` when cloning into a long path because an archived image has a long filename. On Linux use `python3.12 -m venv .venv`, activate the environment, install the same requirements and run `make gate-a`. CI runs the same Python entry point. It fails on missing tools, uncommitted files or an unsuccessful subprocess.

## Change a contract

1. Record the decision and adjust the active specification. Commit the specification before computing its Git provenance. Preserve the archived source versions.
2. Update the independent command inventory in `alpha/operations.json` along with explicit adapters and guards. Add negative and positive fixtures. Keep the migration chain append-only after acceptance.
3. Run `python tests/decision/run.py --write`, `python tests/api/generate.py` and `python -m alpha.inventory --write` in that order. Review the diff and commit the artifacts. `make regenerate` runs these steps with the activated interpreter.
4. Run `python gate_a.py` from a clean checkout. Stop a release on any mismatch. Use an isolated restore to test migration recovery. Changes to persisted contracts require a forward migration and reader compatibility checks.

## Run the WP02 wallet

Use the same environment from the repository root. Run `make wp02` or use the following commands in PowerShell with the virtual environment active.

```powershell
mvn -B -ntp -f tests/db/pom.xml org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy-dependencies
mvn -B -ntp -f services/core/pom.xml clean package
python -X utf8 tests/wallet/run.py
osv-scanner scan source -L services/core/pom.xml
```

The [runner](tests/wallet/run.py) migrates an isolated database, seeds two tenants and balanced opening entries, starts the packaged Java service on loopback and sends signed requests. It terminates and restarts that JVM during recovery tests. The database and application credentials are ephemeral. Use the generated data only. The runner closes the service and container at the end. Check `wallet-server.log` locally for startup failures.

For a separate sandbox host, apply [Flyway migrations](services/core/src/main/resources/db/migration) as the migration owner. Provision a non-owner login inheriting `sentinel_wallet`, live sessions and `CONSUMER` grants scoped to `WALLET`. Use [the test seed](tests/wallet/seed.sql) only in an empty disposable instance. Set `WALLET_DATABASE_URL` (JDBC), `WALLET_DATABASE_USER`, `WALLET_DATABASE_PASSWORD` and two independent Base64 secrets of at least 32 random bytes each, `WALLET_JWT_KEY` and `WALLET_HMAC_KEY`. Keep the HMAC key stable across restarts for replay. Start `java -jar services/core/target/wallet-1.0.0.jar`. The default endpoint is `http://127.0.0.1:8080/api/v1`.

[Sandbox.token](tests/wallet/sandbox.py) illustrates HS256 credentials with issuer `https://sandbox.sentinel.invalid`, audience `sentinel-wallet`, expiry and UUID claims `tenant_id`, `sub` and `sid`. Use the [OpenAPI](contracts/openapi/openapi.yaml) request ID, idempotency key and exact ETag on updates. After a lost reply, retry with the same key, body, reference and original precondition. Use GET for the latest state. The [WP02 report](wp/WP02/exit.md) covers simulated Risk and review inputs, the commands exercised and remaining Gate B dependencies.

## Train synthetic CPU candidates

Use the repository Python 3.12 environment with the dependencies from `pipeline/batch/requirements.txt` and `pipeline/risk/requirements.txt`. From the repository root run `make train-baseline` or `mingw32-make train-baseline` on Windows. The command runs offline. Its JSON result identifies the folder under `build/risk-baseline` and the SHA-256 of the candidate manifest. The development data is synthetic. Keep it local.

The command regenerates development rows with seed 42 and fits B0, B1 and B2 with seed 137. It checks a fixed development manifest after normalizing line endings, then verifies all seven files before publication. Matching output is reusable. A conflicting folder stops publication and stays untouched. See the [development evidence](wp/WP05/baseline-cli.txt) for the parity and shadow commands. The target leaves payment policy unchanged.

## Protect browser checks

Use the Python environment above with Chrome installed and the additional packages in [requirements-test.txt](services/protect/requirements-test.txt) and [evidence requirements](pipeline/evidence/requirements.txt). Build the [local decoder and fixtures](pipeline/evidence/isolated/README.md) first. Check the decoder ID against its recorded inventory. A mismatch blocks the demo checks.

Run `make test-e2e` from a clean repository root. On Windows use `mingw32-make test-e2e PYTHON=.venv/Scripts/python.exe`. Run one invocation at a time and leave the checkout and Maven targets unchanged. The command builds Core once and uses separate temporary PostgreSQL databases, local wallets and headless Chrome. It checks 37 results across 11 Protect suites. The result at `build/test-e2e.json` records the commit, dirty flag, file and JAR hashes, packaged migration count, image IDs and per-suite failures. Accept only a fresh file with an exit code of zero and a clean candidate.

For diagnosis rerun the named script with Python, e.g. `python -X utf8 tests/wallet/run_protect_checks.py`. Keep raw output and server logs private. See the [scope and review](wp/WP10/progress.md#protect-browser-command) before citing results.
