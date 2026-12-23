.PHONY: help check doctor

PYTHON ?= python3

help:
	@printf '%s\n' 'make check   Validate documentation links and whitespace' 'make doctor  Inspect local tool availability (no credentials)' 'Application start/test commands will be added with working integrations.'

check:
	git diff --check
	git diff --cached --check
	$(PYTHON) scripts/check_docs.py

doctor:
	$(PYTHON) scripts/doctor.py
