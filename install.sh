#!/usr/bin/env bash
set -Eeuo pipefail
SOURCE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
WORKSPACE="${1:-$PWD}"
RUN_REFRESH=true
if [[ "${2:-}" == "--no-refresh" ]]; then RUN_REFRESH=false
elif [[ -n "${2:-}" ]]; then echo "Usage: ./install.sh [workspace] [--no-refresh]" >&2; exit 2; fi
[[ -d "$WORKSPACE" ]] || { echo "ERROR: workspace does not exist: $WORKSPACE" >&2; exit 2; }
WORKSPACE="$(cd -- "$WORKSPACE" && pwd -P)"
command -v mani >/dev/null 2>&1 || { echo "ERROR: mani is not installed: https://manicli.com/installation/" >&2; exit 127; }
for required in git uv python3; do
  command -v "$required" >/dev/null 2>&1 || { echo "ERROR: $required is required but not available in PATH" >&2; exit 127; }
done

find_config() {
  local candidate
  for candidate in mani.yaml mani.yml .mani.yaml .mani.yml; do
    [[ -f "$WORKSPACE/$candidate" ]] && { printf '%s\n' "$WORKSPACE/$candidate"; return 0; }
  done
  return 1
}

if ! CONFIG_FILE="$(find_config)"; then
  echo "No mani configuration found; initializing $WORKSPACE"
  (cd -- "$WORKSPACE" && mani init)
  CONFIG_FILE="$(find_config)" || { echo "ERROR: mani init did not create a config" >&2; exit 1; }
fi

mkdir -p -- "$WORKSPACE/.mani"
install -m 0644 "$SOURCE_DIR/mani/uv-fleet-updater.yaml" "$WORKSPACE/.mani/uv-fleet-updater.yaml"
install -m 0644 "$SOURCE_DIR/VERSION" "$WORKSPACE/.mani/uv-fleet-VERSION"
install -m 0755 "$SOURCE_DIR/src/uv_fleet/engine/uv-fleet-updater.sh" "$WORKSPACE/.mani/uv-fleet-updater.sh"
rm -rf -- "$WORKSPACE/.mani/uv-fleet-shell"
mkdir -p -- "$WORKSPACE/.mani/uv-fleet-shell"
for module in "$SOURCE_DIR"/src/uv_fleet/engine/shell/*.sh; do
  install -m 0755 "$module" "$WORKSPACE/.mani/uv-fleet-shell/$(basename -- "$module")"
done
install -m 0755 "$SOURCE_DIR/src/uv_fleet/engine/uv-fleet-inspect.py" "$WORKSPACE/.mani/uv-fleet-inspect.py"
install -m 0755 "$SOURCE_DIR/src/uv_fleet/engine/uv-fleet-report" "$WORKSPACE/.mani/uv-fleet-report"
install -m 0755 "$SOURCE_DIR/src/uv_fleet/engine/uv-fleet-report.py" "$WORKSPACE/.mani/uv-fleet-report.py"
mkdir -p -- "$WORKSPACE/.mani/generated"
install -m 0644 "$SOURCE_DIR/src/uv_fleet/engine/generated/state-vocabulary.json" "$WORKSPACE/.mani/generated/state-vocabulary.json"
install -m 0755 "$SOURCE_DIR/src/uv_fleet/integrations/exclusions.py" "$WORKSPACE/.mani/uv-fleet-exclusions.py"
install -m 0644 "$SOURCE_DIR/AGENTS.md" "$WORKSPACE/.mani/uv-fleet-AGENTS.md"
mkdir -p -- "$WORKSPACE/.mani/uv-fleet-docs"
install -m 0644 "$SOURCE_DIR/docs/QUICKSTART.md" "$WORKSPACE/.mani/uv-fleet-docs/QUICKSTART.md"
install -m 0644 "$SOURCE_DIR/docs/SAFETY.md" "$WORKSPACE/.mani/uv-fleet-docs/SAFETY.md"
install -m 0644 "$SOURCE_DIR/docs/TROUBLESHOOTING.md" "$WORKSPACE/.mani/uv-fleet-docs/TROUBLESHOOTING.md"
install -m 0644 "$SOURCE_DIR/docs/DATAFLOW.md" "$WORKSPACE/.mani/uv-fleet-docs/DATAFLOW.md"

TASK_RELATIVE="./.mani/uv-fleet-updater.yaml"
if ! grep -Fqx -- "  - $TASK_RELATIVE" "$CONFIG_FILE" && ! grep -Fqx -- "- $TASK_RELATIVE" "$CONFIG_FILE"; then
  backup="$CONFIG_FILE.bak.$(date +%Y%m%d%H%M%S)"
  cp -- "$CONFIG_FILE" "$backup"
  tmp="$(mktemp)"
  if grep -Eq '^import:[[:space:]]*$' "$CONFIG_FILE"; then
    awk -v entry="  - $TASK_RELATIVE" '!done && /^import:[[:space:]]*$/ {print; print entry; done=1; next} {print}' "$CONFIG_FILE" > "$tmp"
  elif grep -Eq '^import:[[:space:]]*\[[[:space:]]*\][[:space:]]*$' "$CONFIG_FILE"; then
    awk -v entry="  - $TASK_RELATIVE" '!done && /^import:[[:space:]]*\[[[:space:]]*\][[:space:]]*$/ {print "import:"; print entry; done=1; next} {print}' "$CONFIG_FILE" > "$tmp"
  elif grep -Eq '^import:' "$CONFIG_FILE"; then
    rm -f "$tmp"; echo "ERROR: unsupported inline import in $CONFIG_FILE" >&2; echo "Add manually:  - $TASK_RELATIVE" >&2; exit 1
  else
    { echo "import:"; echo "  - $TASK_RELATIVE"; echo; cat "$CONFIG_FILE"; } > "$tmp"
  fi
  mv -- "$tmp" "$CONFIG_FILE"
  echo "Added uv-fleet-updater import to $(basename "$CONFIG_FILE") (backup: $backup)"
fi

(cd -- "$WORKSPACE" && mani check)
if [[ "$RUN_REFRESH" == true ]]; then (cd -- "$WORKSPACE" && mani refresh); fi

echo
echo "uv-fleet-updater installed in $WORKSPACE"
echo "Recommended:"
echo "  mani run help"
echo "  mani run status"
echo "  mani run init"
echo "  mani run plan"
echo "  mani run update"
echo "  ./.mani/uv-fleet-report --action update"
