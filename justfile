set shell := ["bash", "-euo", "pipefail", "-c"]

_default:
    @just --list

sync:
    uv sync --locked

lock:
    uv lock

run:
    uv run --locked kop

lint:
    uv run --locked ruff check .
    uv run --locked ruff format --check .
    uv run --locked mypy src tests scripts/metrics.py

fix:
    uv run --locked ruff check --fix .
    uv run --locked ruff format .

test *args:
    uv run --locked pytest {{ args }}

test-report:
    uv run --locked pytest --junitxml=reports/junit.xml --cov --cov-report=term --cov-report=xml:reports/coverage.xml

check: lint test-report

build:
    uv build

metrics: test-report
    uv run --locked python scripts/metrics.py
