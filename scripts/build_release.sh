#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$ROOT"

if [[ -f uv.lock ]]; then
  uv sync --group dev --locked
else
  echo "WARNING: uv.lock is missing; using unlocked Python dependencies." >&2
  uv sync --group dev
fi

cd ux
if [[ -f package-lock.json ]]; then
  npm ci
else
  echo "WARNING: ux/package-lock.json is missing; using npm install." >&2
  npm install
fi
cd "$ROOT"

make contracts
make check

rm -rf src/uv_fleet/static
mkdir -p src/uv_fleet/static
cp -a ux/dist/. src/uv_fleet/static/
uv build
