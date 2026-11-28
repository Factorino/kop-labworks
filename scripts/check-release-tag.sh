#!/usr/bin/env bash

# --- Release tag validation --------------------------------------------------
#
# Checks the component and manifest version passed by CI against
# GITHUB_REF_NAME, the checked-out commit and the remote branch.
#
# Related files
#   - .cz.release.toml formats component release tags for `just bump`.
#   - backend.yml and web-client.yml call this script with full Git history.
#   - CONTRIBUTING.md documents creating the annotated tag after review.

set -euo pipefail

# --- Inputs ------------------------------------------------------------------
# CI supplies the component name and manifest version as arguments.

component=$1
version=$2
tag=${GITHUB_REF_NAME:?}

# --- Tag format --------------------------------------------------------------
# Require the component prefix and a stable semantic version.

if [[ ! $version =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ || $tag != "$component-v$version" ]]; then
    printf 'Expected %s-v%s with a version in MAJOR.MINOR.PATCH format, got %s\n' \
        "$component" "$version" "$tag" >&2
    exit 1
fi

# --- Tagged revision ---------------------------------------------------------
# Check that the ref is annotated and resolves to the checked-out commit.

if [[ $(git cat-file -t "refs/tags/$tag") != tag ]]; then
    printf '%s must be an annotated tag\n' "$tag" >&2
    exit 1
fi

if [[ $(git rev-parse "refs/tags/$tag^{commit}") != "$(git rev-parse HEAD)" ]]; then
    printf 'HEAD must match the commit tagged by %s\n' "$tag" >&2
    exit 1
fi

# --- Branch ancestry ---------------------------------------------------------
# Require the tagged commit to be reachable from the component branch.

if ! git merge-base --is-ancestor HEAD "refs/remotes/origin/$component"; then
    printf '%s must point to a commit on origin/%s\n' "$tag" "$component" >&2
    exit 1
fi
