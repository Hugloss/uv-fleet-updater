set -Eeuo pipefail

ACTION="${1:-}"
[[ -n "$ACTION" ]] || { echo "ERROR: an action is required" >&2; exit 2; }

SCRIPT_DIR="${UV_FLEET_ENGINE_DIR:?UV_FLEET_ENGINE_DIR is required}"
if [[ "$(basename -- "$SCRIPT_DIR")" == ".mani" ]]; then
  WORKSPACE_ROOT="$(dirname -- "$SCRIPT_DIR")"
  INSPECTOR="$SCRIPT_DIR/uv-fleet-inspect.py"
  EXCLUSIONS_HELPER="$SCRIPT_DIR/uv-fleet-exclusions.py"
  VERSION_FILE="$SCRIPT_DIR/uv-fleet-VERSION"
else
  # Source-tree/test execution from src/uv_fleet/engine.
  PACKAGE_ROOT="$(cd -- "$SCRIPT_DIR/../../.." && pwd -P)"
  WORKSPACE_ROOT="${UV_FLEET_WORKSPACE_ROOT:-$PACKAGE_ROOT}"
  INSPECTOR="$SCRIPT_DIR/uv-fleet-inspect.py"
  EXCLUSIONS_HELPER="$SCRIPT_DIR/../integrations/exclusions.py"
  VERSION_FILE="$PACKAGE_ROOT/VERSION"
fi
UV_FLEET_UPDATER_VERSION="$(cat "$VERSION_FILE" 2>/dev/null || true)"
REPO_PATH="$(pwd -P)"
REPO_NAME="$(basename -- "$REPO_PATH")"
REPOSITORY_ID="$(python3 -S - "$REPO_PATH" <<'PY_REPOSITORY_ID'
import hashlib,sys
path=sys.argv[1]
print("repo-" + hashlib.sha256(path.encode("utf-8")).hexdigest()[:20])
PY_REPOSITORY_ID
)"
REPO_ID="$REPOSITORY_ID"

UV_FLEET_REMOTE="${UV_FLEET_REMOTE:-auto}"
UV_FLEET_DEFAULT_BRANCH="${UV_FLEET_DEFAULT_BRANCH:-auto}"
UV_FLEET_REQUIRE_REMOTE="${UV_FLEET_REQUIRE_REMOTE:-true}"
UV_FLEET_TEST_COMMAND="${UV_FLEET_TEST_COMMAND:-uv run --locked pytest}"
UV_FLEET_REQUIRE_AUDIT="${UV_FLEET_REQUIRE_AUDIT:-false}"
UV_FLEET_FAIL_ON_AUDIT="${UV_FLEET_FAIL_ON_AUDIT:-true}"
UV_FLEET_AUDIT_TIMEOUT="${UV_FLEET_AUDIT_TIMEOUT:-20}"
UV_FLEET_GIT_TIMEOUT="${UV_FLEET_GIT_TIMEOUT:-30}"
UV_FLEET_EXCLUDE_NEWER="${UV_FLEET_EXCLUDE_NEWER:-}"
UV_FLEET_MALWARE_CHECK="${UV_FLEET_MALWARE_CHECK:-false}"
UV_FLEET_WORKSPACE_MODE="${UV_FLEET_WORKSPACE_MODE:-auto}"
UV_FLEET_REPORTS="${UV_FLEET_REPORTS:-true}"
UV_FLEET_REPORT_HISTORY="${UV_FLEET_REPORT_HISTORY:-false}"
UV_FLEET_MIN_UV_VERSION="${UV_FLEET_MIN_UV_VERSION:-0.12.3}"
UV_FLEET_REQUIRE_PYTHON_PIN="${UV_FLEET_REQUIRE_PYTHON_PIN:-false}"
UV_FLEET_RESOLUTION="${UV_FLEET_RESOLUTION:-}"
UV_FLEET_PRERELEASE="${UV_FLEET_PRERELEASE:-}"
UV_FLEET_PACKAGE="${UV_FLEET_PACKAGE:-}"
UV_FLEET_REVIEW_BRANCH="${UV_FLEET_REVIEW_BRANCH:-}"
UV_FLEET_REVIEW_MESSAGE="${UV_FLEET_REVIEW_MESSAGE:-}"

# Fleet runs group many repository operations; every repository operation also has
# its own identity. EngineRunner exports UV_FLEET_FLEET_RUN_ID as empty for a
# direct operation; mani leaves it unset and its child tasks share the same PPID.
if [[ ! -v UV_FLEET_FLEET_RUN_ID ]]; then
  UV_FLEET_FLEET_RUN_ID="fleet-${ACTION}-${PPID}"
fi
UV_FLEET_OPERATION_ID="${UV_FLEET_OPERATION_ID:-op-${ACTION}-${PPID}-${RANDOM}}"
UV_FLEET_OPERATION_STARTED_AT="${UV_FLEET_OPERATION_STARTED_AT:-$(python3 -S -c 'from datetime import datetime,timezone; print(datetime.now(timezone.utc).isoformat().replace("+00:00","Z"))')}"
UV_FLEET_REPORT_GROUP_ID="${UV_FLEET_FLEET_RUN_ID:-$UV_FLEET_OPERATION_ID}"
PROVENANCE_BEFORE_JSON="null"

state_home="${XDG_STATE_HOME:-${HOME:-/tmp}/.local/state}"
workspace_key="$(printf '%s' "$WORKSPACE_ROOT" | cksum | awk '{print $1}')"
DEFAULT_REPORT_DIR="$state_home/uv-fleet-updater/$workspace_key"
UV_FLEET_REPORT_DIR="${UV_FLEET_REPORT_DIR:-$DEFAULT_REPORT_DIR}"

if [[ -n "$UV_FLEET_EXCLUDE_NEWER" ]]; then
  export UV_EXCLUDE_NEWER="$UV_FLEET_EXCLUDE_NEWER"
fi
if [[ -n "$UV_FLEET_RESOLUTION" ]]; then
  export UV_RESOLUTION="$UV_FLEET_RESOLUTION"
fi
if [[ -n "$UV_FLEET_PRERELEASE" ]]; then
  export UV_PRERELEASE="$UV_FLEET_PRERELEASE"
fi
if [[ "$UV_FLEET_MALWARE_CHECK" == "true" ]]; then
  export UV_MALWARE_CHECK=1
fi

log() { printf '%s\n' "$*"; }
error() { printf 'ERROR: %s\n' "$*" >&2; }
utc_now_iso() { python3 -S -c 'from datetime import datetime,timezone; print(datetime.now(timezone.utc).isoformat().replace("+00:00","Z"))'; }
log_operation_ids() {
  log "Operation ID: $UV_FLEET_OPERATION_ID"
  if [[ -n "$UV_FLEET_FLEET_RUN_ID" ]]; then
    log "Fleet Run ID: $UV_FLEET_FLEET_RUN_ID"
  fi
  return 0
}

exclusion_json() { python3 -S "$EXCLUSIONS_HELPER" check --repo "$REPO_PATH" 2>/dev/null; }
is_repo_excluded() { exclusion_json >/dev/null 2>&1; }
exclusion_reason() {
  local payload
  payload="$(exclusion_json 2>/dev/null || true)"
  [[ -n "$payload" ]] || return 1
  python3 -S - "$payload" <<'PY_EXCLUSION_REASON'
import json,sys
p=json.loads(sys.argv[1])
print(p.get("reason", "Excluded by user"))
PY_EXCLUSION_REASON
}

bool_valid() { [[ "$1" == "true" || "$1" == "false" ]]; }
for _b in "$UV_FLEET_REQUIRE_REMOTE" "$UV_FLEET_REQUIRE_AUDIT" "$UV_FLEET_FAIL_ON_AUDIT" "$UV_FLEET_MALWARE_CHECK" "$UV_FLEET_REPORTS" "$UV_FLEET_REPORT_HISTORY" "$UV_FLEET_REQUIRE_PYTHON_PIN"; do
  bool_valid "$_b" || { error "boolean policy values must be true/false"; exit 2; }
done
case "$UV_FLEET_WORKSPACE_MODE" in auto|root|all) ;; *) error "UV_FLEET_WORKSPACE_MODE must be auto, root, or all"; exit 2 ;; esac
[[ "$UV_FLEET_AUDIT_TIMEOUT" =~ ^[0-9]+$ ]] || { error "UV_FLEET_AUDIT_TIMEOUT must be a non-negative integer number of seconds"; exit 2; }
[[ "$UV_FLEET_GIT_TIMEOUT" =~ ^[0-9]+$ ]] || { error "UV_FLEET_GIT_TIMEOUT must be a non-negative integer number of seconds"; exit 2; }

require_command() {
  command -v "$1" >/dev/null 2>&1 || {
    error "$1 is not installed or not available in PATH"
    return 127
  }
}

# Run an external command with a hard process-group timeout. The helper uses
# only the Python standard library and prevents Git/audit network calls from
# leaving a fleet run stuck forever. A timeout of 0 disables the bound.
run_timed() {
  local seconds="$1"; shift
  if [[ "$seconds" -eq 0 ]]; then
    "$@"
    return $?
  fi
  python3 -S - "$seconds" "$@" <<'PY_TIMED_COMMAND'
import os
import signal
import subprocess
import sys

seconds = int(sys.argv[1])
command = sys.argv[2:]
process = subprocess.Popen(command, start_new_session=True)
try:
    raise SystemExit(process.wait(timeout=seconds))
except subprocess.TimeoutExpired:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()
    raise SystemExit(124)
PY_TIMED_COMMAND
}

version_ge() {
  local current="$1" minimum="$2"
  [[ -z "$minimum" ]] && return 0
  [[ "$(printf '%s\n%s\n' "$minimum" "$current" | sort -V | head -n1)" == "$minimum" ]]
}

uv_numeric_version() {
  uv --version 2>/dev/null | awk '{print $2}' | sed 's/[^0-9.].*$//'
}

inspect_project_json() {
  python3 -S "$INSPECTOR" project-info --repo "$REPO_PATH"
}

json_field() {
  local json="$1" field="$2"
  python3 -S -c 'import json,sys; d=json.load(sys.stdin); v=d.get(sys.argv[1], ""); print("" if v is None else ("true" if v is True else "false" if v is False else v))' "$field" <<<"$json"
}

project_field() {
  local field="$1" json
  json="$(inspect_project_json 2>/dev/null || printf '{}')"
  json_field "$json" "$field"
}

python_selected_version() {
  if uv python find --help 2>&1 | grep -Fq -- '--show-version'; then
    uv python find --show-version 2>/dev/null || true
  fi
}

worktree_visible_files() {
  {
    git diff --name-only HEAD -- 2>/dev/null
    git diff --cached --name-only HEAD -- 2>/dev/null
    git ls-files --others --exclude-standard 2>/dev/null
  } | sed '/^$/d' | sort -u
}

unexpected_update_files() {
  worktree_visible_files | grep -vxF 'uv.lock' || true
}

lock_content_hash() {
  [[ -f uv.lock ]] || { printf 'MISSING\n'; return 0; }
  git hash-object --no-filters -- uv.lock 2>/dev/null || git hash-object -- uv.lock
}

check_git_position_invariant() {
  REPORT_HEAD_AFTER="$(git rev-parse HEAD 2>/dev/null || true)"
  local current_branch
  current_branch="$(git_branch)"
  if [[ -n "$REPORT_HEAD_BEFORE" && "$REPORT_HEAD_AFTER" == "$REPORT_HEAD_BEFORE" && "$current_branch" == "$REPORT_BRANCH" ]]; then
    REPORT_HEAD_INVARIANT="PASSED"
    return 0
  fi
  REPORT_HEAD_INVARIANT="FAILED"
  return 1
}

uv_supports_command() { uv "$1" --help >/dev/null 2>&1; }
uv_lock_supports() { uv lock --help 2>&1 | grep -Fq -- "$1"; }
uv_export_supports_pylock() { uv export --help 2>&1 | grep -Fq -- 'pylock.toml'; }
uv_export_supports_cyclonedx() { uv export --help 2>&1 | grep -Fq -- 'cyclonedx1.5'; }

