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
#   cz                      Run the pinned Commitizen version.
#   pre_commit              Run the pinned pre-commit version.
#
# Keep the runner versions aligned with their CI workflows.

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

# Install the runtime and dev groups declared in pyproject.toml from uv.lock.
sync:
    uv sync --locked

# Refresh uv.lock after updating pyproject.toml.
lock:
    uv lock

# Install and initialize the shared Git hooks from .pre-commit-config.yaml.
hooks:
    {{ pre_commit }} install --install-hooks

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

# --- Processes on the host ---------------------------------------------------
#
#   just run                Run the installed backend CLI.

# Run the entry point declared under project.scripts in pyproject.toml.
run:
    uv run --locked kop

# --- Package build -----------------------------------------------------------
#
#   just build              Build the wheel and source distribution.

# Build a wheel and source distribution for the backend workflow.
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

# --- Cleanup -----------------------------------------------------------------
#
#   just clean              Remove generated reports, builds, and caches.

# Delete generated reports, package builds and analysis caches.
clean:
    rm -rf .ruff_cache .mypy_cache .pytest_cache .import_linter_cache reports dist build .coverage
    find src tests scripts -type d -name __pycache__ -prune -exec rm -rf {} +

# --- Aggregate checks --------------------------------------------------------
#
#   just check              Run static analysis and generate test reports.

# Use the same lint and test entry points as the backend workflow.
check: lint test-report
