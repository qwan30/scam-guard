PYTHON ?= python
.PHONY: gate-a test regenerate wp02

gate-a test:
	$(PYTHON) gate_a.py

wp02:
	mvn -B -ntp -f tests/db/pom.xml org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy-dependencies
	mvn -B -ntp -f services/core/pom.xml clean package
	$(PYTHON) -X utf8 tests/wallet/run.py
	osv-scanner scan source -L services/core/pom.xml

regenerate:
	$(PYTHON) tests/decision/run.py --write
	$(PYTHON) tests/api/generate.py
	$(PYTHON) -m alpha.inventory --write
