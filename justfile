set shell := ["bash", "-euo", "pipefail", "-c"]
set positional-arguments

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

# --- Stage metrics -----------------------------------------------------------
#
#   just metrics            Collect metrics after a fresh test run.
#   just metrics-report     Collect metrics from existing reports.

# Measure a revision locally, including a fresh run of the tests.
metrics *args: test-report
    uv run --locked python scripts/metrics.py "$@"

# Collect metrics from the test reports that CI has already generated.
metrics-report *args:
    uv run --locked python scripts/metrics.py "$@"
