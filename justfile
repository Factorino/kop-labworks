# --- Web client task runner --------------------------------------------------
#
# Provides the local entry points used by web-client.yml. Run `just --list`
# to see the recipes. Ordinary recipe lines run in separate shells.
#
# Related files
#   - .node-version selects Node in CI. package.json declares the minimum and commands.
#   - package-lock.json pins the dependencies `just sync` installs.
#   - TOOLING.md maps the recipes to npm, Docker and the release workflow.
#   - .cz.toml and .cz.release.toml configure commits and releases.

# --- Shell settings ----------------------------------------------------------

set shell := ["bash", "-euo", "pipefail", "-c"]
set positional-arguments

# --- Tool commands -----------------------------------------------------------

cz := "uvx --from commitizen==4.18.1 cz"
pre_commit := "uvx --from pre-commit==4.7.0 pre-commit"

# --- Default recipe ----------------------------------------------------------

_default:
    @just --list

# --- Environment and development ---------------------------------------------

# Install package-lock.json using the Node version selected by .node-version in CI.
sync:
    npm ci

# Refresh the lockfile after editing package.json.
lock:
    npm install --package-lock-only

# Run the local server from vite.config.ts. .env.local can enable the API proxy.
run:
    npm run dev

# --- Formatting and verification ---------------------------------------------

# Apply .prettierrc.yaml to the same files checked by `just lint`.
fix:
    npm run format

# Check formatting using .prettierrc.yaml and .prettierignore.
lint:
    npm run format:check

# Run the same formatting, TypeScript and build checks as web-client.yml.
check: lint build

# --- Static build and archive ------------------------------------------------

# package.json runs TypeScript using tsconfig.json before Vite writes dist/.
build:
    npm run build

# Preview the contents of dist/ with the local settings in vite.config.ts.
preview:
    npm run preview

# --- Git hooks and dependency audit ------------------------------------------

# Install the Git hooks defined in .pre-commit-config.yaml.
hooks:
    {{ pre_commit }} install --install-hooks

# Run all applicable pre-commit hooks over tracked files.
pre-commit:
    {{ pre_commit }} run --all-files --show-diff-on-failure

# Audit the dependencies in package-lock.json.
audit:
    npm audit

# --- Cleanup -----------------------------------------------------------------

# Remove the generated client bundle and local release archive.
clean:
    rm -rf dist web-client.tar.gz
