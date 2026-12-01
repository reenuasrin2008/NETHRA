PYTHON ?= python3.11
VENV_PIPELINE := .venv-pipeline
VENV_RUNTIME := .venv-runtime
PORT ?= 8080
CONFIG ?= configs/demo.yaml
BASE_URL ?= http://127.0.0.1:$(PORT)

.PHONY: setup-pipeline setup-runtime build-web fetch-data pipeline pipeline-edge api test lint smoke demo

setup-pipeline:
	$(PYTHON) -m venv $(VENV_PIPELINE)
	$(VENV_PIPELINE)/bin/pip install --upgrade pip wheel
	$(VENV_PIPELINE)/bin/pip install -r requirements-pipeline.txt
	$(VENV_PIPELINE)/bin/pip install --no-deps -e .

setup-runtime:
	$(PYTHON) -m venv $(VENV_RUNTIME)
	$(VENV_RUNTIME)/bin/pip install --upgrade pip wheel
	$(VENV_RUNTIME)/bin/pip install -r requirements-runtime.txt
	$(VENV_RUNTIME)/bin/pip install --no-deps -e .

build-web:
	cd web && npm ci && npm run build

fetch-data:
	$(VENV_PIPELINE)/bin/python scripts/fetch_data.py --config $(CONFIG)

pipeline:
	$(VENV_PIPELINE)/bin/python -m dra.pipeline.run --config $(CONFIG)

pipeline-edge:
	$(VENV_PIPELINE)/bin/python -m dra.pipeline.run --config $(CONFIG) --edge

api:
	$(VENV_RUNTIME)/bin/uvicorn dra.api.main:app --host 0.0.0.0 --port $(PORT)

test:
	$(VENV_RUNTIME)/bin/pytest

lint:
	$(VENV_RUNTIME)/bin/ruff check src scripts tests

smoke:
	bash scripts/smoke_test.sh $(BASE_URL)

demo: setup-runtime build-web api
