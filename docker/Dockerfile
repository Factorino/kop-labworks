# syntax=docker/dockerfile:1

# --- Backend container image -------------------------------------------------
#
# Builds and installs the wheel, adds test tools in the tests stage, and
# ships the installed CLI and runtime dependencies in the final stage.
#
# Related files
#   - .dockerignore selects the build inputs.
#   - pyproject.toml and uv.lock define the locked environment.
#   - docker-compose.yml targets runtime and docker-compose.testing.yml targets tests.
#   - backend.yml checks both targets and publish.yml pushes the release image.
#
# Recipes
#   `just build-image`, `just run-container`, `just test-container`.

# --- Stage: base -------------------------------------------------------------
# Build and runtime use the same interpreter so /opt/venv stays portable
# between stages. The digest pins the multi-platform image index.

FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Apply Debian security updates once for both the test and runtime stages.
# Python and its dependencies still use the pinned image and uv.lock.
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update --error-on=any \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# --- Stage: build ------------------------------------------------------------
# Populate the runtime dependencies first so source edits keep that cache.

FROM base AS build

COPY --from=ghcr.io/astral-sh/uv:0.12.5@sha256:e85be844203885286c60ffad8a858d48afb6c5a5c237ca0e67f12e74b8f174b1 /uv /usr/local/bin/uv

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON=/usr/local/bin/python3 \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy

COPY pyproject.toml uv.lock README.md LICENSE ./

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-default-groups --no-install-project

COPY src/ src/

RUN --mount=type=cache,target=/root/.cache/uv \
    uv build --wheel --out-dir /tmp/wheels \
    && uv pip install --python /opt/venv/bin/python --no-deps /tmp/wheels/*.whl

# --- Stage: tests ------------------------------------------------------------
# Keep the wheel installed while adding the locked test tools. Pytest imports
# kop from the virtual environment, using the same configs as a host run.

FROM build AS tests

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-default-groups --group test --no-install-project --inexact

COPY .pytest.toml .coveragerc ./
COPY tests/ tests/

ENV PATH="/opt/venv/bin:${PATH}"

# Clear the host unit-test filter so Compose runs every test.
CMD ["pytest", "-m", "", "--cov", "--cov-report=term"]

# --- Stage: runtime ----------------------------------------------------------
# Run the CLI with a fixed unprivileged UID. No checkout is needed at runtime.

FROM base AS runtime

RUN groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --no-create-home --home-dir /app app \
    && chown app:app /app

COPY --from=build --chown=app:app /opt/venv /opt/venv

ENV PATH="/opt/venv/bin:${PATH}" \
    VIRTUAL_ENV=/opt/venv

# Local recipes pass the package version and source revision.
ARG VERSION=local
ARG VCS_REF=unknown

LABEL org.opencontainers.image.title="kop-backend" \
      org.opencontainers.image.description="Personal blog aggregator backend" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${VCS_REF}"

USER app

CMD ["kop-cli"]
