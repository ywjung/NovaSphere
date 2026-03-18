PYTHON ?= python3
VENV ?= .venv
VENV_PYTHON := $(VENV)/bin/python

.PHONY: setup up down logs test

setup:
	$(PYTHON) -m venv $(VENV)
	$(VENV_PYTHON) -m pip install --upgrade pip
	$(VENV_PYTHON) -m pip install -r requirements.txt

up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f api

test:
	@test -x $(VENV_PYTHON) || (echo "Run 'make setup' first."; exit 1)
	$(VENV_PYTHON) -m pytest -q
