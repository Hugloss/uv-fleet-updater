#!/usr/bin/env bash
set -Eeuo pipefail
WORKSPACE="${1:-$PWD}"
SOURCE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
printf 'uv-fleet-updater: %s\n' "$(cat "$SOURCE_DIR/VERSION" 2>/dev/null || echo unknown)"
printf 'uv-fleet-updater doctor\n-----------------------\n'
for c in bash git uv mani python3; do
  if command -v "$c" >/dev/null 2>&1; then
    case "$c" in
      uv) v="$(uv --version)";; mani) v="$(mani --version)";; git) v="$(git --version)";; python3) v="$(python3 --version)";; bash) v="$(bash --version | head -1)";; esac
    printf '%-8s OK  %s\n' "$c" "$v"
  else printf '%-8s MISSING\n' "$c"; fi
done
if [[ -d "$WORKSPACE" ]]; then
  WORKSPACE="$(cd -- "$WORKSPACE" && pwd -P)"
  printf 'workspace: %s\n' "$WORKSPACE"
  printf 'task file: %s\n' "$([[ -f "$WORKSPACE/.mani/uv-fleet-updater.yaml" ]] && echo installed || echo missing)"
  printf 'runner: %s\n' "$([[ -x "$WORKSPACE/.mani/uv-fleet-updater.sh" ]] && echo installed || echo missing)"
printf 'inspector: %s\n' "$([[ -x "$WORKSPACE/.mani/uv-fleet-inspect.py" ]] && echo installed || echo missing)"
  printf 'reporter: %s\n' "$([[ -x "$WORKSPACE/.mani/uv-fleet-report" ]] && echo installed || echo missing)"
printf 'agent guide: %s\n' "$([[ -f "$WORKSPACE/.mani/uv-fleet-AGENTS.md" ]] && echo installed || echo missing)"
  command -v mani >/dev/null 2>&1 && (cd -- "$WORKSPACE" && mani check) || true
fi
