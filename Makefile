PYTHON ?= $(if $(wildcard .venv/Scripts/python.exe),.venv/Scripts/python.exe,$(if $(wildcard .venv/bin/python),.venv/bin/python,python))
.PHONY: gate-a test regenerate wp02 wp09 benchmark-agents review-integration

gate-a test:
	$(PYTHON) gate_a.py

wp02:
	mvn -B -ntp -f tests/db/pom.xml org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy-dependencies
	mvn -B -ntp -f services/core/pom.xml clean package
	$(PYTHON) -X utf8 tests/wallet/run.py
	osv-scanner scan source -L services/core/pom.xml

wp09:
	$(PYTHON) -m pytest -q pipeline/agents

benchmark-agents:
	$(PYTHON) -m pipeline.agents.benchmark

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
