#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$ROOT"
command -v uv >/dev/null 2>&1 || { echo "uv is required" >&2; exit 127; }
command -v npm >/dev/null 2>&1 || { echo "npm is required for the React UX" >&2; exit 127; }
cleanup() { jobs -pr | xargs -r kill 2>/dev/null || true; }
trap cleanup EXIT INT TERM
uv run uvicorn uv_fleet.api.app:app --host 127.0.0.1 --port 8787 --reload &
(
  cd ux
  npm run dev
) &
wait
