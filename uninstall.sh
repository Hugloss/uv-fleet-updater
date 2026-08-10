#!/usr/bin/env bash
set -Eeuo pipefail
WORKSPACE="${1:-$PWD}"
WORKSPACE="$(cd -- "$WORKSPACE" && pwd -P)"
TASK_RELATIVE="./.mani/uv-fleet-updater.yaml"
for config in mani.yaml mani.yml .mani.yaml .mani.yml; do
  if [[ -f "$WORKSPACE/$config" ]]; then
    sed -i.bak "\\|^[[:space:]]*- $TASK_RELATIVE[[:space:]]*$|d" "$WORKSPACE/$config" 2>/dev/null || true
    rm -f "$WORKSPACE/$config.bak"
    break
  fi
done
rm -f -- "$WORKSPACE/.mani/uv-fleet-updater.yaml" "$WORKSPACE/.mani/uv-fleet-VERSION" "$WORKSPACE/.mani/uv-fleet-updater.sh" "$WORKSPACE/.mani/uv-fleet-inspect.py" "$WORKSPACE/.mani/uv-fleet-report" "$WORKSPACE/.mani/uv-fleet-report.py" "$WORKSPACE/.mani/generated/state-vocabulary.json" "$WORKSPACE/.mani/uv-fleet-exclusions.py" "$WORKSPACE/.mani/uv-fleet-AGENTS.md"
rm -rf -- "$WORKSPACE/.mani/uv-fleet-docs" "$WORKSPACE/.mani/uv-fleet-shell" "$WORKSPACE/.mani/generated"
echo "Removed uv-fleet-updater from $WORKSPACE"
echo "External reports and the global repository exclusion policy were preserved."
echo "Use 'uv-fleet excluded' to review exclusions or delete the local exclusions file manually."
