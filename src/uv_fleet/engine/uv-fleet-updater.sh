#!/usr/bin/env bash
set -Eeuo pipefail

# Thin standalone launcher. Deterministic engine responsibilities live in
# focused shell modules so contributors never edit one 1,800-line script.
UV_FLEET_ENGINE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
export UV_FLEET_ENGINE_DIR
MODULE_DIR="$UV_FLEET_ENGINE_DIR/shell"
[[ -d "$MODULE_DIR" ]] || MODULE_DIR="$UV_FLEET_ENGINE_DIR/uv-fleet-shell"

for module in bootstrap git project reporting readiness updates commands dispatch; do
  # shellcheck source=/dev/null
  source "$MODULE_DIR/$module.sh"
done
