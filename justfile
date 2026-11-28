set shell := ["bash", "-euo", "pipefail", "-c"]

_default:
    @just --list

sync:
    npm ci

lock:
    npm install --package-lock-only

run:
    npm run dev

fix:
    npm run format

check:
    npm run format:check
    just build

build:
    npm run build

preview:
    npm run preview
