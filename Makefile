PYTHON ?= python
.PHONY: gate-a test regenerate

gate-a test:
	$(PYTHON) gate_a.py

regenerate:
	$(PYTHON) tests/decision/run.py --write
	$(PYTHON) tests/api/generate.py
	$(PYTHON) -m alpha.inventory --write
