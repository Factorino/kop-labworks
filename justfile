# --- Backend task runner -----------------------------------------------------
#
# Provides the local entry points used by backend.yml and metrics.yml.
# Run `just --list` to see the public recipes. Ordinary recipe lines run
# in separate shells. The test-container shebang keeps its trap in one shell.
#
# Related files
#   - pyproject.toml, .python-version and uv.lock define the Python environment.
#   - TOOLING.md maps the recipes to tools, reports and Docker entry points.
#   - .cz.toml and .cz.release.toml configure commits and releases.

# --- Shell settings ----------------------------------------------------------
#
#   shell                   Use Bash with strict error handling.
#   positional-arguments    Pass recipe arguments through "$@".

set shell := ["bash", "-euo", "pipefail", "-c"]
set positional-arguments  # Recipes forward quoted arguments using "$@".

# --- Tool commands -----------------------------------------------------------
#
#   compose                 Run Docker Compose for the development stack.
#   compose_testing         Run Docker Compose for the test stack.
#   cz                      Run the pinned Commitizen version.
#   pre_commit              Run the pinned pre-commit version.
#
# Keep the runner versions aligned with their CI workflows.

compose := "docker compose -f docker/docker-compose.yml"
compose_testing := "docker compose -f docker/docker-compose.testing.yml"
cz := "uvx --from commitizen==4.18.1 cz"
pre_commit := "uvx --from pre-commit==4.7.0 pre-commit"

# --- Default recipe ----------------------------------------------------------
#
#   just                    List the available recipes.

_default:
    @just --list

# --- Dependencies and environment --------------------------------------------
#
#   just sync               Install locked dependencies.
#   just lock               Refresh the dependency lockfile.
#   just hooks              Install Git hooks.
#   just init               Prepare local settings and secrets.

# Install the runtime and dev groups declared in pyproject.toml from uv.lock.
sync:
    uv sync --locked

# Refresh uv.lock after updating pyproject.toml.
lock:
    uv lock

# Install and initialize the shared Git hooks from .pre-commit-config.yaml.
hooks:
    {{ pre_commit }} install --install-hooks

# Initialize settings and secrets, importing existing local values if present.
init: sync
    uv run --locked python scripts/local_stack.py init

# --- Static analysis ---------------------------------------------------------
#
#   just lint               Check code style, types, and import rules.
#   just fix                Apply Ruff fixes and format code.
#   just pre-commit         Run hooks over tracked files.
#   just audit              Check locked dependencies for known vulnerabilities.

# .ruff.toml checks style, .mypy.ini checks types, .importlinter checks layers.
lint:
    uv run --locked ruff check .
    uv run --locked ruff format --check .
    uv run --locked mypy
    uv run --locked lint-imports

# Apply the same Ruff rules that `just lint` checks.
fix:
    uv run --locked ruff check --fix .
    uv run --locked ruff format .

# Run all applicable pre-commit hooks over tracked files.
pre-commit:
    {{ pre_commit }} run --all-files --show-diff-on-failure

# Verify the locked dependency set, including tool groups.
audit:
    uv export --locked --no-emit-project --all-groups --format requirements.txt | uv run --locked pip-audit --disable-pip --requirement /dev/stdin

# --- Tests and reports -------------------------------------------------------
#
#   just test               Run unit tests by default.
#   just cov                Show test coverage.
#   just test-report        Write JUnit and coverage reports.
#   just test-container     Run the full suite in Docker Compose.

# Run unit tests by default and forward arguments to pytest.
test *args:
    uv run --locked pytest "$@"

# Run with coverage from .coveragerc and accept the same options as `just test`.
cov *args:
    uv run --locked pytest --cov --cov-report=term-missing "$@"

# backend.yml uploads reports/. scripts/metrics.py reads coverage.xml and junit.xml.
test-report:
    uv run --locked pytest --junitxml=reports/junit.xml --cov \
        --cov-report=term --cov-report=xml --cov-report=html

# Run the full suite against the wheel in a dedicated Compose project.
test-container:
    #!/usr/bin/env bash
    set -euo pipefail
    project="kop-backend-test-$$"
    trap '{{ compose_testing }} -p "$project" down --volumes --remove-orphans' EXIT
    {{ compose_testing }} -p "$project" up --build --abort-on-container-exit --exit-code-from tests tests

# --- Docker ------------------------------------------------------------------
#
#   _stack                  Forward internal commands to the selected Compose stack.
#   just up                 Start services and wait for their health checks.
#   just stop               Stop services and keep their containers and volumes.
#   just restart            Restart existing service containers.
#   just down               Remove stack containers and networks.
#   just ps                 List stack containers.
#   just logs               Follow service logs.
#   just build-image        Build the backend runtime image.
#   just run-container      Run the backend CLI in the runtime image.
#
# scripts/local_stack.py loads the backend settings and selects the Compose
# files. The local environment publishes ports on loopback.

_stack environment *args:
    @uv run --locked python scripts/local_stack.py compose "$@"

# Start the selected services and wait for their health checks.
up environment="local" *services:
    @just _stack "$1" up -d --wait "${@:2}"

# Stop the selected services while keeping their containers and volumes.
stop environment="local" *services:
    @just _stack "$1" stop "${@:2}"

# Restart existing service containers.
restart environment="local" *services:
    @just _stack "$1" restart "${@:2}"

# Remove the stack containers and networks.
down environment="local" *args:
    @just _stack "$1" down "${@:2}"

# List containers in the selected stack.
ps environment="local" *args:
    @just _stack "$1" ps "${@:2}"

# Follow the selected services with a short log history.
logs environment="local" *services:
    @just _stack "$1" logs -f --tail=100 "${@:2}"

# Build the runtime stage defined in docker/Dockerfile.
build-image:
    {{ compose }} build --build-arg VERSION="$(uv version --short)" \
        --build-arg VCS_REF="$(git rev-parse HEAD)" backend

# Run the installed kop-cli command in the runtime image.
run-container:
    {{ compose }} run --rm --no-deps -T backend

# --- Processes on the host ---------------------------------------------------
#
#   just processes          Start commands defined in Procfile.
#   just run                Run the installed backend CLI.

# Launch the commands that Procfile declares in the host environment.
processes *names:
    uv run --locked honcho start "$@"

# Run the entry point declared under project.scripts in pyproject.toml.
run *args:
    uv run --locked kop-cli "$@"

# --- Package build -----------------------------------------------------------
#
#   just build              Build the wheel and source distribution.

# Build a wheel and source distribution for the backend workflow.
build:
    uv build

# --- Version and changelog ---------------------------------------------------
#
#   just commit             Compose a commit interactively after review.
#   just bump               Prepare a version update.
#   just changelog          Preview release notes.

# Compose a commit interactively after review.
commit:
    {{ cz }} commit

# Preview with --dry-run. The version-files-only option leaves Git refs alone.
bump *args:
    {{ cz }} --config .cz.release.toml bump --version-files-only "$@"

# Preview the changelog for the next release using Conventional Commits.
changelog *args:
    {{ cz }} --config .cz.release.toml changelog --dry-run "$@"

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

# --- Cleanup -----------------------------------------------------------------
#
#   just teardown           Remove the stack and its persistent volumes.
#   just clean              Remove generated reports, builds, and caches.

# Remove the infrastructure and its persistent volumes.
teardown environment="local":
    @just _stack "$1" down --volumes --remove-orphans

# Delete generated reports, package builds and analysis caches.
clean:
    rm -rf .ruff_cache .mypy_cache .pytest_cache .import_linter_cache reports dist build .coverage
    find src tests scripts -type d -name __pycache__ -prune -exec rm -rf {} +

# --- Aggregate checks --------------------------------------------------------
#
#   just check              Run static analysis and generate test reports.

# Use the same lint and test entry points as the backend workflow.
check: lint test-report
