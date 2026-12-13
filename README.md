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

Only contract oracles run here. Live authorization, payment services, production stores and measured model or UX outcomes belong to later gates. Application roles cannot invoke the privileged posting or decision persistence helpers during Alpha.
