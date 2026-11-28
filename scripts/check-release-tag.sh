#!/usr/bin/env bash
set -euo pipefail

component=$1
version=$2
tag=${GITHUB_REF_NAME:?}

if [[ ! $version =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ || $tag != "$component-v$version" ]]; then
    printf 'Expected %s-v%s with a version in MAJOR.MINOR.PATCH format, got %s\n' \
        "$component" "$version" "$tag" >&2
    exit 1
fi

if [[ $(git cat-file -t "refs/tags/$tag") != tag ]]; then
    printf '%s must be an annotated tag\n' "$tag" >&2
    exit 1
fi

if [[ $(git rev-parse "refs/tags/$tag^{commit}") != "$(git rev-parse HEAD)" ]]; then
    printf 'HEAD must match the commit tagged by %s\n' "$tag" >&2
    exit 1
fi

if ! git merge-base --is-ancestor HEAD "refs/remotes/origin/$component"; then
    printf '%s must point to a commit on origin/%s\n' "$tag" "$component" >&2
    exit 1
fi
