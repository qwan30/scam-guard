PYTHON ?= python
E2E_MAKE := $(MAKE)
.PHONY: gate-a test regenerate wp02 review-integration wallet-build test-e2e

gate-a test:
	$(PYTHON) gate_a.py

wallet-build:
	mvn -B -ntp -f tests/db/pom.xml org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy-dependencies
	mvn -B -ntp -f services/core/pom.xml clean package

test-e2e:
	@$(PYTHON) -X utf8 -u tests/wallet/browser_suite.py "$(E2E_MAKE)"

wp02: wallet-build
	$(PYTHON) -X utf8 tests/wallet/run.py
	osv-scanner scan source -L services/core/pom.xml

review-integration: wp02
	$(PYTHON) -X utf8 tests/api/run.py
	$(PYTHON) -X utf8 tests/payee/run_payee.py
	$(PYTHON) -X utf8 tests/cases/run_cases.py
	$(PYTHON) -X utf8 tests/cases/run_decision.py
	$(PYTHON) -X utf8 tests/cases/run_review.py
	$(PYTHON) -X utf8 tests/cases/run_capacity.py
	$(PYTHON) -X utf8 tests/cases/run_routing.py

regenerate:
	$(PYTHON) tests/decision/run.py --write
	$(PYTHON) tests/api/generate.py
	$(PYTHON) -m alpha.inventory --write

.PHONY: reconcile
reconcile:
	@$(PYTHON) -X utf8 -m pipeline.reconcile

.PHONY: train-baseline
train-baseline:
	@$(PYTHON) -X utf8 -m pipeline.risk.baseline

.PHONY: benchmark-data
benchmark-data:
	@$(PYTHON) -X utf8 -m research.benchmark_data

.PHONY: bootstrap
bootstrap:
	@$(PYTHON) -X utf8 tests/wallet/local_bootstrap.py

.PHONY: up migrate seed down
up migrate seed down:
	@$(PYTHON) -X utf8 tests/wallet/local_stack.py $@
