#!/usr/bin/env bash
set -Eeuo pipefail

ACTION="${1:-}"
[[ -n "$ACTION" ]] || { echo "ERROR: an action is required" >&2; exit 2; }

# mani may contain non-project directories. Keep them silent so omit_empty_rows works.
# help is workspace-level and intentionally works without a pyproject.toml.
if [[ "$ACTION" != "help" ]]; then [[ -f pyproject.toml ]] || exit 0; fi

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
if [[ "$(basename -- "$SCRIPT_DIR")" == ".mani" ]]; then
  WORKSPACE_ROOT="$(dirname -- "$SCRIPT_DIR")"
  INSPECTOR="$SCRIPT_DIR/uv-fleet-inspect.py"
  VERSION_FILE="$SCRIPT_DIR/uv-fleet-VERSION"
else
  # Source-tree/test execution.
  WORKSPACE_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd -P)"
  INSPECTOR="$SCRIPT_DIR/uv-fleet-inspect.py"
  VERSION_FILE="$WORKSPACE_ROOT/VERSION"
fi
UV_FLEET_UPDATER_VERSION="$(cat "$VERSION_FILE" 2>/dev/null || printf 'unknown')"
REPO_PATH="$(pwd -P)"
REPO_NAME="$(basename -- "$REPO_PATH")"
REPO_ID="${REPO_NAME}-$(printf '%s' "$REPO_PATH" | cksum | awk '{print $1}')"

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
UV_FLEET_MIN_UV_VERSION="${UV_FLEET_MIN_UV_VERSION:-0.10.0}"
UV_FLEET_REQUIRE_PYTHON_PIN="${UV_FLEET_REQUIRE_PYTHON_PIN:-false}"
UV_FLEET_RESOLUTION="${UV_FLEET_RESOLUTION:-}"
UV_FLEET_PRERELEASE="${UV_FLEET_PRERELEASE:-}"
UV_FLEET_READ_FORKS="${UV_FLEET_READ_FORKS:-4}"

# A user/agent can provide a stable run id explicitly. Otherwise, shells launched
# by one mani process share its parent PID, which groups fleet reports naturally.
UV_FLEET_RUN_ID="${UV_FLEET_RUN_ID:-${ACTION}-${PPID}}"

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
  else
    printf 'UNKNOWN\n'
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

is_git_repo() { git rev-parse --is-inside-work-tree >/dev/null 2>&1; }
is_git_root() {
  local top
  top="$(git rev-parse --show-toplevel 2>/dev/null || true)"
  [[ -n "$top" && "$(cd -- "$top" && pwd -P)" == "$REPO_PATH" ]]
}

git_branch() {
  local branch
  branch="$(git branch --show-current 2>/dev/null || true)"
  [[ -n "$branch" ]] && printf '%s\n' "$branch" || printf 'DETACHED\n'
}

git_is_clean() { [[ -z "$(git status --porcelain --untracked-files=normal 2>/dev/null)" ]]; }
git_worktree_state() { git_is_clean && printf 'CLEAN\n' || printf 'DIRTY\n'; }

current_upstream() { git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || true; }

choose_remote() {
  if [[ "$UV_FLEET_REMOTE" != "auto" ]]; then
    git remote | grep -Fxq "$UV_FLEET_REMOTE" && { printf '%s\n' "$UV_FLEET_REMOTE"; return 0; }
    return 1
  fi

  local upstream upstream_remote remotes count
  upstream="$(current_upstream)"
  if [[ "$upstream" == */* ]]; then
    upstream_remote="${upstream%%/*}"
    if git remote | grep -Fxq "$upstream_remote"; then
      printf '%s\n' "$upstream_remote"
      return 0
    fi
  fi

  if git remote | grep -Fxq origin; then
    printf 'origin\n'
    return 0
  fi

  remotes="$(git remote)"
  count="$(printf '%s\n' "$remotes" | sed '/^$/d' | wc -l | tr -d ' ')"
  [[ "$count" == "1" ]] && { printf '%s\n' "$remotes"; return 0; }
  return 1
}

fetch_remote() { run_timed "$UV_FLEET_GIT_TIMEOUT" git fetch --prune "$1" >/dev/null 2>&1; }

remote_default_branch() {
  local remote="$1" remote_head ls_head
  remote_head="$(git symbolic-ref --quiet --short "refs/remotes/$remote/HEAD" 2>/dev/null || true)"
  remote_head="${remote_head#${remote}/}"
  if [[ -n "$remote_head" ]]; then printf '%s\n' "$remote_head"; return 0; fi

  ls_head="$(run_timed "$UV_FLEET_GIT_TIMEOUT" git ls-remote --symref "$remote" HEAD 2>/dev/null | awk '/^ref:/ {sub("refs/heads/", "", $2); print $2; exit}')"
  [[ -n "$ls_head" ]] && { printf '%s\n' "$ls_head"; return 0; }
  return 1
}

choose_default_branch() {
  local remote="${1:-}" current candidate
  if [[ "$UV_FLEET_DEFAULT_BRANCH" != "auto" ]]; then
    printf '%s\n' "$UV_FLEET_DEFAULT_BRANCH"
    return 0
  fi

  if [[ -n "$remote" ]]; then
    candidate="$(remote_default_branch "$remote" || true)"
    [[ -n "$candidate" ]] && { printf '%s\n' "$candidate"; return 0; }
  fi

  current="$(git_branch)"
  if [[ "$current" == "main" || "$current" == "master" ]]; then printf '%s\n' "$current"; return 0; fi
  for candidate in main master; do
    if git show-ref --verify --quiet "refs/heads/$candidate"; then printf '%s\n' "$candidate"; return 0; fi
    if [[ -n "$remote" ]] && git show-ref --verify --quiet "refs/remotes/$remote/$candidate"; then printf '%s\n' "$candidate"; return 0; fi
  done
  return 1
}

ensure_default_branch() {
  local remote="$1" target="$2" current
  current="$(git_branch)"
  [[ "$current" == "$target" ]] && return 0
  if git show-ref --verify --quiet "refs/heads/$target"; then git switch "$target" >/dev/null; return 0; fi
  if [[ -n "$remote" ]] && git show-ref --verify --quiet "refs/remotes/$remote/$target"; then
    git switch --track -c "$target" "$remote/$target" >/dev/null
    return 0
  fi
  return 1
}

ensure_upstream() {
  local branch="$1" remote="$2" upstream
  upstream="$(current_upstream)"
  if [[ -n "$upstream" ]]; then printf '%s\n' "$upstream"; return 0; fi
  if [[ -n "$remote" ]] && git show-ref --verify --quiet "refs/remotes/$remote/$branch"; then
    git branch --set-upstream-to="$remote/$branch" "$branch" >/dev/null
    printf '%s/%s\n' "$remote" "$branch"
    return 0
  fi
  return 1
}

remote_state() {
  local upstream="$1" counts ahead behind
  counts="$(git rev-list --left-right --count "HEAD...$upstream" 2>/dev/null)" || { printf 'UNAVAILABLE\n'; return 1; }
  ahead="${counts%%[[:space:]]*}"
  behind="${counts##*[[:space:]]}"
  if (( ahead == 0 && behind == 0 )); then printf 'UP_TO_DATE\n'
  elif (( ahead == 0 && behind > 0 )); then printf 'BEHIND\n'
  elif (( ahead > 0 && behind == 0 )); then printf 'AHEAD\n'
  else printf 'DIVERGED\n'; fi
}

# branch initial remote_name default_branch remote_state final reason next_action
# PREPARE=true allows only safe fixes: branch switch, upstream setup, fast-forward.
git_readiness() {
  local prepare="${1:-false}" branch initial remote_name default_branch upstream rstate expected_upstream fetch_rc
  branch="$(git_branch)"
  initial="$(git_worktree_state)"

  if ! is_git_repo; then
    printf 'UNKNOWN\tNOT_GIT\tNONE\tUNKNOWN\tUNAVAILABLE\tNOT_GIT\tNot a Git repository\tInitialize or clone it with Git\n'
    return 1
  fi
  if ! is_git_root; then
    printf '%s\t%s\tNONE\tUNKNOWN\tNOT_CHECKED\tWRONG_PROJECT_ROOT\tmani project path is not the Git repository root\tPoint the mani project at the Git repository root\n' "$branch" "$initial"
    return 1
  fi
  if [[ "$initial" != "CLEAN" ]]; then
    printf '%s\t%s\tNONE\tUNKNOWN\tNOT_CHECKED\tDIRTY\tWorking tree has local changes\tCommit, stash, or discard changes; then rerun init\n' "$branch" "$initial"
    return 1
  fi

  remote_name="$(choose_remote || true)"
  if [[ -z "$remote_name" ]]; then
    if [[ "$UV_FLEET_REQUIRE_REMOTE" == "true" ]]; then
      printf '%s\t%s\tNONE\tUNKNOWN\tNO_REMOTE\tCLEAN\tNo unambiguous Git remote was found\tConfigure a remote or set UV_FLEET_REMOTE, then rerun init\n' "$branch" "$initial"
      return 1
    fi
    default_branch="$(choose_default_branch "" || true)"
    [[ -n "$default_branch" ]] || {
      printf '%s\t%s\tNONE\tUNKNOWN\tLOCAL_ONLY\tCLEAN\tNo default branch could be determined\tSet UV_FLEET_DEFAULT_BRANCH and rerun init\n' "$branch" "$initial"
      return 1
    }
    if [[ "$branch" != "$default_branch" ]]; then
      if [[ "$prepare" == "true" ]] && ensure_default_branch "" "$default_branch"; then branch="$default_branch"; else
        printf '%s\t%s\tNONE\t%s\tLOCAL_ONLY\tCLEAN\tRepository is not on its default branch\tSwitch to %s or run mani run init\n' "$branch" "$initial" "$default_branch" "$default_branch"
        return 1
      fi
    fi
    printf '%s\t%s\tNONE\t%s\tLOCAL_ONLY\tCLEAN\t\t\n' "$branch" "$initial" "$default_branch"
    return 0
  fi

  if fetch_remote "$remote_name"; then
    :
  else
    fetch_rc=$?
    if [[ "$fetch_rc" -eq 124 ]]; then
      printf '%s\t%s\t%s\tUNKNOWN\tUNAVAILABLE\tCLEAN\tGit fetch timed out after %s seconds\tCheck remote/network/authentication or increase UV_FLEET_GIT_TIMEOUT, then rerun init\n' "$branch" "$initial" "$remote_name" "$UV_FLEET_GIT_TIMEOUT"
    else
      printf '%s\t%s\t%s\tUNKNOWN\tUNAVAILABLE\tCLEAN\tFailed to fetch remote %s\tFix authentication/network access and rerun init\n' "$branch" "$initial" "$remote_name" "$remote_name"
    fi
    return 1
  fi

  default_branch="$(choose_default_branch "$remote_name" || true)"
  if [[ -z "$default_branch" ]]; then
    printf '%s\t%s\t%s\tUNKNOWN\tNO_DEFAULT_BRANCH\tCLEAN\tCould not determine the remote default branch\tSet UV_FLEET_DEFAULT_BRANCH explicitly and rerun init\n' "$branch" "$initial" "$remote_name"
    return 1
  fi

  if [[ "$branch" != "$default_branch" ]]; then
    if [[ "$prepare" == "true" ]]; then
      if ! ensure_default_branch "$remote_name" "$default_branch"; then
        printf '%s\t%s\t%s\t%s\tNOT_CHECKED\tCLEAN\tCould not switch to %s\tSwitch to the default branch manually and rerun init\n' "$branch" "$initial" "$remote_name" "$default_branch" "$default_branch"
        return 1
      fi
      branch="$default_branch"
    else
      printf '%s\t%s\t%s\t%s\tNOT_CHECKED\tCLEAN\tRepository is not on the default branch\tRun mani run init to switch clean repositories safely\n' "$branch" "$initial" "$remote_name" "$default_branch"
      return 1
    fi
  fi

  upstream="$(current_upstream)"
  expected_upstream="$remote_name/$default_branch"
  if [[ -z "$upstream" && "$prepare" == "true" ]]; then
    upstream="$(ensure_upstream "$branch" "$remote_name" || true)"
  fi
  if [[ -z "$upstream" ]]; then
    printf '%s\t%s\t%s\t%s\tNO_UPSTREAM\tCLEAN\tDefault branch has no upstream\tRun mani run init to configure %s safely\n' "$branch" "$initial" "$remote_name" "$default_branch" "$expected_upstream"
    return 1
  fi
  if [[ "$upstream" != "$expected_upstream" ]]; then
    printf '%s\t%s\t%s\t%s\tWRONG_UPSTREAM\tCLEAN\tDefault branch tracks %s instead of %s\tFix the upstream mapping and rerun init\n' "$branch" "$initial" "$remote_name" "$default_branch" "$upstream" "$expected_upstream"
    return 1
  fi

  rstate="$(remote_state "$upstream" || true)"
  case "$rstate" in
    UP_TO_DATE)
      printf '%s\t%s\t%s\t%s\tUP_TO_DATE\tCLEAN\t\t\n' "$branch" "$initial" "$remote_name" "$default_branch"
      return 0
      ;;
    BEHIND)
      if [[ "$prepare" == "true" ]] && git merge --ff-only "$upstream" >/dev/null 2>&1; then
        printf '%s\t%s\t%s\t%s\tUP_TO_DATE\tCLEAN\t\t\n' "$branch" "$initial" "$remote_name" "$default_branch"
        return 0
      fi
      printf '%s\t%s\t%s\t%s\tBEHIND\tCLEAN\tLocal default branch is behind %s\tRun mani run init to fast-forward it safely\n' "$branch" "$initial" "$remote_name" "$default_branch" "$upstream"
      return 1
      ;;
    AHEAD)
      printf '%s\t%s\t%s\t%s\tAHEAD\tCLEAN\tLocal default branch contains unpushed commits\tReview/push the commits manually, then rerun init\n' "$branch" "$initial" "$remote_name" "$default_branch"
      return 1
      ;;
    DIVERGED)
      printf '%s\t%s\t%s\t%s\tDIVERGED\tCLEAN\tLocal and remote default branches have diverged\tResolve divergence manually, then rerun init\n' "$branch" "$initial" "$remote_name" "$default_branch"
      return 1
      ;;
    *)
      printf '%s\t%s\t%s\t%s\tUNAVAILABLE\tCLEAN\tUnable to compare local and upstream branches\tRepair Git upstream state and rerun init\n' "$branch" "$initial" "$remote_name" "$default_branch"
      return 1
      ;;
  esac
}

is_workspace_root() {
  awk '
    /^[[:space:]]*#/ {next}
    /^[[:space:]]*\[tool\.uv\.workspace\][[:space:]]*(#.*)?$/ {found=1}
    END {exit(found ? 0 : 1)}
  ' pyproject.toml
}

workspace_scope() {
  case "$UV_FLEET_WORKSPACE_MODE" in
    all) printf 'ALL_PACKAGES\n' ;;
    root) printf 'ROOT_ONLY\n' ;;
    auto) if is_workspace_root; then printf 'ALL_PACKAGES\n'; else printf 'ROOT_ONLY\n'; fi ;;
  esac
}

uv_sync_locked() {
  local args=(sync --locked)
  [[ "$(workspace_scope)" == "ALL_PACKAGES" ]] && args+=(--all-packages)
  uv "${args[@]}"
}
uv_sync_check() {
  local args=(sync --check)
  [[ "$(workspace_scope)" == "ALL_PACKAGES" ]] && args+=(--all-packages)
  uv "${args[@]}"
}
uv_export_snapshot() {
  local destination="$1" args=(export --frozen --format pylock.toml)
  [[ "$(workspace_scope)" == "ALL_PACKAGES" ]] && args+=(--all-packages)
  uv "${args[@]}" > "$destination"
}
uv_export_sbom() {
  local destination="$1" args=(export --frozen --format cyclonedx1.5)
  [[ "$(workspace_scope)" == "ALL_PACKAGES" ]] && args+=(--all-packages)
  uv "${args[@]}" > "$destination"
}

run_tests() { bash -c "$UV_FLEET_TEST_COMMAND"; }

run_uv_audit() {
  local show_output="${1:-false}"
  if ! uv_supports_command audit; then
    printf 'NOT_SUPPORTED\n'
    [[ "$UV_FLEET_REQUIRE_AUDIT" == "true" ]] && return 2 || return 0
  fi
  local tmp rc=0
  tmp="$(mktemp)"
  local -a audit_cmd=(uv audit --frozen)
  if uv audit --help 2>&1 | grep -Fq -- '--output-format'; then
    audit_cmd+=(--output-format json)
  fi
  run_timed "$UV_FLEET_AUDIT_TIMEOUT" "${audit_cmd[@]}" >"$tmp" 2>&1 || rc=$?
  if [[ "$show_output" == "true" && -s "$tmp" ]]; then
    cat -- "$tmp"
  fi
  rm -f -- "$tmp"
  case "$rc" in
    0) printf 'PASSED\n'; return 0 ;;
    1) printf 'VULNERABILITIES_FOUND\n'; return 1 ;;
    *) printf 'UNAVAILABLE\n'; return 2 ;;
  esac
}

snapshot_file() {
  local path="$1" destination="$2"
  if [[ -f "$path" ]]; then cp -- "$path" "$destination"; else : > "$destination.missing"; fi
}
file_state() {
  local before="$1" current="$2"
  if [[ -f "$before.missing" ]]; then [[ -f "$current" ]] && printf 'CHANGED\n' || printf 'MISSING\n'; return; fi
  [[ -f "$current" ]] || { printf 'MISSING\n'; return; }
  cmp -s -- "$before" "$current" && printf 'UNCHANGED\n' || printf 'CHANGED\n'
}

REPORT_REQUIRES_PYTHON="UNKNOWN"
REPORT_PYTHON_PIN="UNPINNED"
REPORT_PYTHON_SELECTED="UNKNOWN"
REPORT_UV_REQUIRED_VERSION="NOT_CONFIGURED"
REPORT_UV_VERSION_STATUS="UNKNOWN"
REPORT_RESOLUTION_STRATEGY="highest"
REPORT_PRERELEASE_POLICY="if-necessary-or-explicit"
REPORT_COOLDOWN_POLICY="NONE"
REPORT_INDEX_POLICY="DEFAULT_OR_USER_CONFIG"
REPORT_DIRECT_DEPENDENCIES=0
REPORT_LOCK_DRIFT="NOT_RUN"
REPORT_WORKTREE_INVARIANT="NOT_RUN"
REPORT_HEAD_INVARIANT="NOT_RUN"
REPORT_UNEXPECTED_FILES=""

refresh_project_metadata() {
  local meta pin required index configured_resolution configured_prerelease configured_cooldown current_uv
  meta="$(inspect_project_json 2>/dev/null || printf '{}')"
  REPORT_REQUIRES_PYTHON="$(json_field "$meta" requires_python)"; [[ -n "$REPORT_REQUIRES_PYTHON" ]] || REPORT_REQUIRES_PYTHON="NOT_DECLARED"
  pin="$(json_field "$meta" python_pin)"; REPORT_PYTHON_PIN="${pin:-UNPINNED}"
  REPORT_PYTHON_SELECTED="$(python_selected_version)"; [[ -n "$REPORT_PYTHON_SELECTED" ]] || REPORT_PYTHON_SELECTED="UNKNOWN"
  required="$(json_field "$meta" uv_required_version)"; REPORT_UV_REQUIRED_VERSION="${required:-NOT_CONFIGURED}"
  configured_resolution="$(json_field "$meta" resolution)"; REPORT_RESOLUTION_STRATEGY="${UV_FLEET_RESOLUTION:-${UV_RESOLUTION:-${configured_resolution:-highest}}}"
  configured_prerelease="$(json_field "$meta" prerelease)"; REPORT_PRERELEASE_POLICY="${UV_FLEET_PRERELEASE:-${UV_PRERELEASE:-${configured_prerelease:-if-necessary-or-explicit}}}"
  configured_cooldown="$(json_field "$meta" exclude_newer)"; REPORT_COOLDOWN_POLICY="${UV_FLEET_EXCLUDE_NEWER:-${UV_EXCLUDE_NEWER:-${configured_cooldown:-NONE}}}"
  index="$(json_field "$meta" index_configured)"; [[ "$index" == "true" ]] && REPORT_INDEX_POLICY="PROJECT_CONFIGURED" || REPORT_INDEX_POLICY="DEFAULT_OR_USER_CONFIG"
  REPORT_DIRECT_DEPENDENCIES="$(json_field "$meta" direct_dependency_count)"; [[ -n "$REPORT_DIRECT_DEPENDENCIES" ]] || REPORT_DIRECT_DEPENDENCIES=0
  current_uv="$(uv_numeric_version 2>/dev/null || true)"
  if [[ -z "$current_uv" ]]; then REPORT_UV_VERSION_STATUS="MISSING"
  elif version_ge "$current_uv" "$UV_FLEET_MIN_UV_VERSION"; then REPORT_UV_VERSION_STATUS="COMPATIBLE"
  else REPORT_UV_VERSION_STATUS="TOO_OLD"; fi
}

python_baseline_ok() {
  refresh_project_metadata
  [[ "$REPORT_UV_VERSION_STATUS" == "COMPATIBLE" ]] || return 1
  if [[ "$UV_FLEET_REQUIRE_PYTHON_PIN" == "true" && "$REPORT_PYTHON_PIN" == "UNPINNED" ]]; then
    return 1
  fi
  return 0
}

DIFF_CHANGED=0
DIFF_ADDED=0
DIFF_REMOVED=0
DIFF_VERSION_CHANGES=0
DIFF_SOURCE_CHANGES=0
DIFF_ARTIFACT_CHANGES=0
DIFF_ARTIFACT_ONLY_CHANGES=0
DIFF_DIRECT_CHANGED=0
DIFF_TRANSITIVE_CHANGED=0
DIFF_DETAILS_FILE=""
DIFF_JSON_FILE=""
DIFF_TMP=""
compute_pylock_diff() {
  local before="$1" after="$2" tmp
  DIFF_CHANGED=0; DIFF_ADDED=0; DIFF_REMOVED=0; DIFF_VERSION_CHANGES=0
  DIFF_SOURCE_CHANGES=0; DIFF_ARTIFACT_CHANGES=0; DIFF_ARTIFACT_ONLY_CHANGES=0
  DIFF_DIRECT_CHANGED=0; DIFF_TRANSITIVE_CHANGED=0
  tmp="$(mktemp -d)"; DIFF_TMP="$tmp"; DIFF_DETAILS_FILE="$tmp/details.tsv"; DIFF_JSON_FILE="$tmp/diff.json"
  : > "$DIFF_DETAILS_FILE"
  [[ -f "$before" && -f "$after" ]] || return 0
  if ! python3 -S "$INSPECTOR" diff --repo "$REPO_PATH" --before "$before" --after "$after" > "$DIFF_JSON_FILE"; then
    return 1
  fi
  read -r DIFF_CHANGED DIFF_ADDED DIFF_REMOVED DIFF_VERSION_CHANGES DIFF_SOURCE_CHANGES DIFF_ARTIFACT_CHANGES DIFF_ARTIFACT_ONLY_CHANGES DIFF_DIRECT_CHANGED DIFF_TRANSITIVE_CHANGED < <(
    python3 -S - "$DIFF_JSON_FILE" <<'PY2'
import json,sys
p=json.load(open(sys.argv[1], encoding="utf-8"))
keys=("packages_changed","added","removed","version_changes","source_changes","artifact_changes","artifact_only_changes","direct_changed","transitive_changed")
print(*(p.get(k,0) for k in keys))
PY2
  )
  python3 -S - "$DIFF_JSON_FILE" > "$DIFF_DETAILS_FILE" <<'PY2'
import json,sys
p=json.load(open(sys.argv[1], encoding="utf-8"))
for c in p.get("changes", []):
    flags=[]
    if c.get("added"): flags.append("ADDED")
    if c.get("removed"): flags.append("REMOVED")
    if c.get("version_changed"): flags.append("VERSION")
    if c.get("source_changed"): flags.append("SOURCE")
    if c.get("artifact_changed"): flags.append("ARTIFACT")
    print("\t".join([c.get("name",""), c.get("dependency_kind","transitive"), c.get("before","-"), c.get("after","-"), ",".join(flags) or "METADATA"]))
PY2
}

print_dependency_diff() {
  log "Dependency Change Summary"
  log "  Packages Changed: $DIFF_CHANGED"
  log "  Direct Changed: $DIFF_DIRECT_CHANGED"
  log "  Transitive Changed: $DIFF_TRANSITIVE_CHANGED"
  log "  Added: $DIFF_ADDED"
  log "  Removed: $DIFF_REMOVED"
  log "  Version Changes: $DIFF_VERSION_CHANGES"
  log "  Source Changes: $DIFF_SOURCE_CHANGES"
  log "  Artifact Changes: $DIFF_ARTIFACT_CHANGES"
  log "  Artifact-only Changes: $DIFF_ARTIFACT_ONLY_CHANGES"
  if [[ -s "$DIFF_DETAILS_FILE" ]]; then
    log ""
    log "Changed Packages"
    while IFS=$'\t' read -r name kind old new flags; do
      log "  $name [$kind]: $old -> $new ($flags)"
    done < "$DIFF_DETAILS_FILE"
  fi
}

json_escape() {
  local s="$1"
  s=${s//\\/\\\\}; s=${s//\"/\\\"}; s=${s//$'\n'/\\n}; s=${s//$'\r'/\\r}; s=${s//$'\t'/\\t}
  printf '%s' "$s"
}

REPORT_EXECUTION="NOT_RUN"; REPORT_VERDICT="UNKNOWN"; REPORT_BRANCH="UNKNOWN"; REPORT_INITIAL="UNKNOWN"
REPORT_REMOTE_NAME="NONE"; REPORT_DEFAULT_BRANCH="UNKNOWN"; REPORT_REMOTE_STATE="NOT_CHECKED"; REPORT_FINAL="UNKNOWN"
REPORT_RESOLUTION="NOT_RUN"; REPORT_PYPROJECT="UNCHANGED"; REPORT_LOCK="MISSING"; REPORT_SNAPSHOT="NOT_RUN"
REPORT_SYNC="NOT_RUN"; REPORT_LOCK_VALID="NOT_RUN"; REPORT_ENV_VALID="NOT_RUN"; REPORT_SECURITY="NOT_RUN"; REPORT_TESTS="NOT_RUN"
REPORT_REASON=""; REPORT_NEXT=""; REPORT_HEAD_BEFORE=""; REPORT_HEAD_AFTER=""; REPORT_PATH=""

write_json_report() {
  [[ "$UV_FLEET_REPORTS" == "true" ]] || return 0
  refresh_project_metadata >/dev/null 2>&1 || true
  local dir file now git_version uv_version python_version workspace report_action
  report_action="$ACTION"
  dir="$UV_FLEET_REPORT_DIR/latest/$report_action"
  mkdir -p -- "$dir"
  file="$dir/$REPO_ID.json"
  now="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  git_version="$(git --version 2>/dev/null || true)"
  uv_version="$(uv --version 2>/dev/null || true)"
  python_version="$(python3 --version 2>/dev/null || python --version 2>/dev/null || true)"
  workspace="$(workspace_scope)"
  {
    printf '{\n'
    printf '  "schema_version": 2,\n'
    printf '  "generated_at": "%s",\n' "$(json_escape "$now")"
    printf '  "run_id": "%s",\n' "$(json_escape "$UV_FLEET_RUN_ID")"
    printf '  "action": "%s",\n' "$(json_escape "$report_action")"
    printf '  "repository": {"name": "%s", "path": "%s"},\n' "$(json_escape "$REPO_NAME")" "$(json_escape "$REPO_PATH")"
    printf '  "tools": {"uv_fleet_updater": "%s", "uv": "%s", "uv_minimum": "%s", "uv_status": "%s", "git": "%s", "python": "%s"},\n' \
      "$(json_escape "$UV_FLEET_UPDATER_VERSION")" "$(json_escape "$uv_version")" "$(json_escape "$UV_FLEET_MIN_UV_VERSION")" "$(json_escape "$REPORT_UV_VERSION_STATUS")" "$(json_escape "$git_version")" "$(json_escape "$python_version")"
    printf '  "python": {"requires": "%s", "pin": "%s", "selected": "%s", "pin_required": %s},\n' \
      "$(json_escape "$REPORT_REQUIRES_PYTHON")" "$(json_escape "$REPORT_PYTHON_PIN")" "$(json_escape "$REPORT_PYTHON_SELECTED")" "$UV_FLEET_REQUIRE_PYTHON_PIN"
    printf '  "policy": {"remote": "%s", "default_branch": "%s", "require_remote": %s, "test_command": "%s", "require_audit": %s, "fail_on_audit": %s, "audit_timeout_seconds": %d, "git_timeout_seconds": %d, "exclude_newer": "%s", "malware_check": %s, "workspace_mode": "%s", "workspace_scope": "%s", "resolution": "%s", "prerelease": "%s", "index_policy": "%s", "uv_required_version": "%s"},\n' \
      "$(json_escape "$UV_FLEET_REMOTE")" "$(json_escape "$UV_FLEET_DEFAULT_BRANCH")" "$UV_FLEET_REQUIRE_REMOTE" "$(json_escape "$UV_FLEET_TEST_COMMAND")" "$UV_FLEET_REQUIRE_AUDIT" "$UV_FLEET_FAIL_ON_AUDIT" "$UV_FLEET_AUDIT_TIMEOUT" "$UV_FLEET_GIT_TIMEOUT" "$(json_escape "$REPORT_COOLDOWN_POLICY")" "$UV_FLEET_MALWARE_CHECK" "$(json_escape "$UV_FLEET_WORKSPACE_MODE")" "$(json_escape "$workspace")" "$(json_escape "$REPORT_RESOLUTION_STRATEGY")" "$(json_escape "$REPORT_PRERELEASE_POLICY")" "$(json_escape "$REPORT_INDEX_POLICY")" "$(json_escape "$REPORT_UV_REQUIRED_VERSION")"
    printf '  "execution_status": "%s",\n' "$(json_escape "$REPORT_EXECUTION")"
    printf '  "repository_verdict": "%s",\n' "$(json_escape "$REPORT_VERDICT")"
    printf '  "git": {"branch": "%s", "initial_state": "%s", "remote_name": "%s", "default_branch": "%s", "remote_state": "%s", "final_state": "%s", "head_before": "%s", "head_after": "%s", "head_invariant": "%s", "worktree_invariant": "%s", "unexpected_files": [' \
      "$(json_escape "$REPORT_BRANCH")" "$(json_escape "$REPORT_INITIAL")" "$(json_escape "$REPORT_REMOTE_NAME")" "$(json_escape "$REPORT_DEFAULT_BRANCH")" "$(json_escape "$REPORT_REMOTE_STATE")" "$(json_escape "$REPORT_FINAL")" "$(json_escape "$REPORT_HEAD_BEFORE")" "$(json_escape "$REPORT_HEAD_AFTER")" "$(json_escape "$REPORT_HEAD_INVARIANT")" "$(json_escape "$REPORT_WORKTREE_INVARIANT")"
    local first=true unexpected
    while IFS= read -r unexpected; do
      [[ -n "$unexpected" ]] || continue
      $first || printf ','
      first=false
      printf '"%s"' "$(json_escape "$unexpected")"
    done <<< "$REPORT_UNEXPECTED_FILES"
    printf ']},\n'
    printf '  "dependencies": {"resolution": "%s", "pyproject_toml": "%s", "uv_lock": "%s", "lock_drift": "%s", "standard_snapshot": "%s", "direct_dependency_count": %d, "packages_changed": %d, "direct_changed": %d, "transitive_changed": %d, "added": %d, "removed": %d, "version_changes": %d, "source_changes": %d, "artifact_changes": %d, "artifact_only_changes": %d, "changes": [' \
      "$(json_escape "$REPORT_RESOLUTION")" "$(json_escape "$REPORT_PYPROJECT")" "$(json_escape "$REPORT_LOCK")" "$(json_escape "$REPORT_LOCK_DRIFT")" "$(json_escape "$REPORT_SNAPSHOT")" "$REPORT_DIRECT_DEPENDENCIES" "$DIFF_CHANGED" "$DIFF_DIRECT_CHANGED" "$DIFF_TRANSITIVE_CHANGED" "$DIFF_ADDED" "$DIFF_REMOVED" "$DIFF_VERSION_CHANGES" "$DIFF_SOURCE_CHANGES" "$DIFF_ARTIFACT_CHANGES" "$DIFF_ARTIFACT_ONLY_CHANGES"
    first=true
    local name kind old new flags
    if [[ -n "$DIFF_DETAILS_FILE" && -f "$DIFF_DETAILS_FILE" ]]; then
      while IFS=$'\t' read -r name kind old new flags; do
        $first || printf ','
        first=false
        printf '{"name":"%s","dependency_kind":"%s","before":"%s","after":"%s","changes":"%s"}' \
          "$(json_escape "$name")" "$(json_escape "$kind")" "$(json_escape "$old")" "$(json_escape "$new")" "$(json_escape "$flags")"
      done < "$DIFF_DETAILS_FILE"
    fi
    printf ']},\n'
    printf '  "validation": {"environment_sync": "%s", "lockfile": "%s", "environment": "%s", "security_audit": "%s", "tests": "%s"},\n' \
      "$(json_escape "$REPORT_SYNC")" "$(json_escape "$REPORT_LOCK_VALID")" "$(json_escape "$REPORT_ENV_VALID")" "$(json_escape "$REPORT_SECURITY")" "$(json_escape "$REPORT_TESTS")"
    printf '  "reason": "%s",\n' "$(json_escape "$REPORT_REASON")"
    printf '  "next_action": "%s"\n' "$(json_escape "$REPORT_NEXT")"
    printf '}\n'
  } > "$file"
  REPORT_PATH="$file"
  if [[ "$UV_FLEET_REPORT_HISTORY" == "true" ]]; then
    local history_dir="$UV_FLEET_REPORT_DIR/history/$report_action/$UV_FLEET_RUN_ID"
    mkdir -p -- "$history_dir"
    cp -- "$file" "$history_dir/$REPO_ID.json"
  fi
}

print_summary() {
  refresh_project_metadata >/dev/null 2>&1 || true
  log "Repository: $REPO_NAME"
  log "Run ID: $UV_FLEET_RUN_ID"
  log "Execution Status: $REPORT_EXECUTION"
  log "Repository Verdict: $REPORT_VERDICT"
  log ""
  log "Git"
  log "  Branch: $REPORT_BRANCH"
  log "  Initial State: $REPORT_INITIAL"
  log "  Remote Name: $REPORT_REMOTE_NAME"
  log "  Default Branch: $REPORT_DEFAULT_BRANCH"
  log "  Remote State: $REPORT_REMOTE_STATE"
  log "  Final State: $REPORT_FINAL"
  log "  HEAD Invariant: $REPORT_HEAD_INVARIANT"
  log "  Worktree Invariant: $REPORT_WORKTREE_INVARIANT"
  if [[ -n "$REPORT_UNEXPECTED_FILES" ]]; then
    log "  Unexpected Files:"
    while IFS= read -r file; do [[ -n "$file" ]] && log "    $file"; done <<< "$REPORT_UNEXPECTED_FILES"
  fi
  log ""
  log "Python / Toolchain"
  log "  requires-python: $REPORT_REQUIRES_PYTHON"
  log "  .python-version: $REPORT_PYTHON_PIN"
  log "  Selected Python: $REPORT_PYTHON_SELECTED"
  log "  uv Minimum: $UV_FLEET_MIN_UV_VERSION"
  log "  uv Status: $REPORT_UV_VERSION_STATUS"
  log "  Repository uv Requirement: $REPORT_UV_REQUIRED_VERSION"
  log ""
  log "Resolution Policy"
  log "  Strategy: $REPORT_RESOLUTION_STRATEGY"
  log "  Pre-releases: $REPORT_PRERELEASE_POLICY"
  log "  Cooldown: $REPORT_COOLDOWN_POLICY"
  log "  Index: $REPORT_INDEX_POLICY"
  log ""
  log "Dependencies"
  log "  Resolution: $REPORT_RESOLUTION"
  log "  pyproject.toml: $REPORT_PYPROJECT"
  log "  uv.lock: $REPORT_LOCK"
  log "  Lock Drift: $REPORT_LOCK_DRIFT"
  log "  Standard Snapshot: $REPORT_SNAPSHOT"
  log ""
  log "Validation"
  log "  Environment Sync: $REPORT_SYNC"
  log "  Lockfile: $REPORT_LOCK_VALID"
  log "  Environment: $REPORT_ENV_VALID"
  log "  Security Audit: $REPORT_SECURITY"
  log "  Tests: $REPORT_TESTS"
  [[ -n "$REPORT_REASON" ]] && { log ""; log "Reason:"; log "  $REPORT_REASON"; }
  [[ -n "$REPORT_NEXT" ]] && { log ""; log "Next Action:"; log "  $REPORT_NEXT"; }
  write_json_report
  [[ -n "$REPORT_PATH" ]] && { log ""; log "Report: $REPORT_PATH"; }
  return 0
}

set_git_report_from_fields() {
  local fields="$1"
  IFS=$'\t' read -r REPORT_BRANCH REPORT_INITIAL REPORT_REMOTE_NAME REPORT_DEFAULT_BRANCH REPORT_REMOTE_STATE REPORT_FINAL REPORT_REASON REPORT_NEXT <<< "$fields"
}

capability_check() {
  require_command git || return 1
  require_command uv || return 1
  require_command python3 || return 1
  [[ -x "$INSPECTOR" || -f "$INSPECTOR" ]] || { error "uv-fleet-inspect.py is missing; reinstall uv-fleet-updater"; return 1; }
  local current_uv
  current_uv="$(uv_numeric_version)"
  version_ge "$current_uv" "$UV_FLEET_MIN_UV_VERSION" || { error "uv $current_uv is older than required fleet minimum $UV_FLEET_MIN_UV_VERSION"; return 1; }
  uv_lock_supports '--dry-run' || { error "installed uv lacks 'uv lock --dry-run'; upgrade uv"; return 1; }
  uv_export_supports_pylock || { error "installed uv lacks pylock.toml export; upgrade uv"; return 1; }
  if [[ "$UV_FLEET_REQUIRE_AUDIT" == "true" ]] && ! uv_supports_command audit; then
    error "UV_FLEET_REQUIRE_AUDIT=true but installed uv has no audit command; upgrade uv"
    return 1
  fi
  refresh_project_metadata >/dev/null 2>&1 || true
  if [[ "$UV_FLEET_REQUIRE_PYTHON_PIN" == "true" && "$REPORT_PYTHON_PIN" == "UNPINNED" ]]; then
    error "UV_FLEET_REQUIRE_PYTHON_PIN=true but .python-version is missing; use mani run python-pin version=3.12"
    return 1
  fi
  return 0
}

# sync lock_validation env_validation tests reason
baseline_uv() {
  local sync_state="NOT_RUN" lock_validation="NOT_RUN" env_validation="NOT_RUN" tests="NOT_RUN"
  if [[ ! -f uv.lock ]]; then printf 'NOT_RUN\tMISSING\tNOT_RUN\tNOT_RUN\tuv.lock is missing\n'; return 1; fi
  if ! uv lock --check >/dev/null 2>&1; then printf 'NOT_RUN\tINVALID\tNOT_RUN\tNOT_RUN\tuv.lock is not current with pyproject.toml\n'; return 1; fi
  lock_validation="VALID"
  if ! uv_sync_locked >/dev/null 2>&1; then printf 'FAILED\t%s\tNOT_RUN\tNOT_RUN\tuv sync --locked failed\n' "$lock_validation"; return 1; fi
  sync_state="PASSED"
  if ! uv_sync_check >/dev/null 2>&1; then printf '%s\t%s\tINVALID\tNOT_RUN\tuv sync --check failed\n' "$sync_state" "$lock_validation"; return 1; fi
  env_validation="VALID"
  if ! run_tests >/dev/null 2>&1; then printf '%s\t%s\t%s\tFAILED\tthe configured baseline test command failed\n' "$sync_state" "$lock_validation" "$env_validation"; return 1; fi
  tests="PASSED"
  printf '%s\t%s\t%s\t%s\t\n' "$sync_state" "$lock_validation" "$env_validation" "$tests"
}

apply_baseline_fields() {
  local baseline="$1" reason
  IFS=$'\t' read -r REPORT_SYNC REPORT_LOCK_VALID REPORT_ENV_VALID REPORT_TESTS reason <<< "$baseline"
  [[ -n "$reason" ]] && REPORT_REASON="$reason"
  return 0
}

run_init() {
  if ! capability_check >/dev/null 2>&1; then
    REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_REASON="Required Git/uv/Python capabilities or policy are missing"; REPORT_NEXT="Run mani run uv-doctor, fix the reported toolchain/policy issue, then rerun init"; print_summary; return 0
  fi
  local fields baseline security
  if ! fields="$(git_readiness true)"; then
    set_git_report_from_fields "$fields"
    REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_LOCK="$([[ -f uv.lock ]] && echo UNCHANGED || echo MISSING)"; print_summary; return 0
  fi
  set_git_report_from_fields "$fields"
  REPORT_HEAD_BEFORE="$(git rev-parse HEAD)"; REPORT_HEAD_AFTER="$REPORT_HEAD_BEFORE"; REPORT_HEAD_INVARIANT="NOT_RUN"
  REPORT_LOCK="$([[ -f uv.lock ]] && echo UNCHANGED || echo MISSING)"; REPORT_LOCK_DRIFT="NONE"
  if ! baseline="$(baseline_uv)"; then
    apply_baseline_fields "$baseline"
    REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_RESOLUTION="BASELINE_INVALID"; REPORT_WORKTREE_INVARIANT="FAILED"; REPORT_NEXT="Fix the baseline and rerun mani run init"; print_summary; return 0
  fi
  apply_baseline_fields "$baseline"
  if ! check_git_position_invariant; then
    REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_RESOLUTION="BASELINE_INVALID"; REPORT_REASON="Git branch or HEAD changed during baseline verification"; REPORT_NEXT="Restore the expected default branch/commit, fix the baseline command that changed Git state, then rerun init"; print_summary; return 0
  fi
  security="$(run_uv_audit || true)"; REPORT_SECURITY="$security"
  REPORT_RESOLUTION="BASELINE_VALIDATED"; REPORT_SNAPSHOT="VALID"
  local snapshot_tmp
  snapshot_tmp="$(mktemp)"
  if ! uv_export_snapshot "$snapshot_tmp" >/dev/null 2>&1; then REPORT_SNAPSHOT="FAILED"; fi
  rm -f -- "$snapshot_tmp"
  REPORT_UNEXPECTED_FILES="$(worktree_visible_files)"
  if [[ -z "$REPORT_UNEXPECTED_FILES" ]]; then
    REPORT_WORKTREE_INVARIANT="PASSED"
    if [[ "$UV_FLEET_REQUIRE_AUDIT" == "true" && ( "$REPORT_SECURITY" == "UNAVAILABLE" || "$REPORT_SECURITY" == "NOT_SUPPORTED" ) ]]; then
      REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_FINAL="CLEAN"; REPORT_REASON="Security audit is required but could not be completed"; REPORT_NEXT="Restore audit capability/connectivity, then rerun mani run init"
    else
      REPORT_EXECUTION="COMPLETED"; REPORT_VERDICT="READY"; REPORT_FINAL="CLEAN"; REPORT_NEXT="Ready. Optional: mani run plan. To update: mani run update"
      if [[ "$REPORT_SECURITY" == "VULNERABILITIES_FOUND" ]]; then REPORT_NEXT="Baseline passes; mani run update may remediate reported vulnerabilities"; fi
      if [[ "$REPORT_SECURITY" == "UNAVAILABLE" ]]; then REPORT_NEXT="Baseline passes, but the vulnerability service was unavailable; retry audit when connectivity is restored"; fi
    fi
  else
    REPORT_WORKTREE_INVARIANT="FAILED"
    REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_FINAL="UNEXPECTED_BASELINE_CHANGES"; REPORT_REASON="Baseline verification created Git-visible files"; REPORT_NEXT="Review the listed files and .gitignore, clean the repo, then rerun init"
  fi
  print_summary
}

run_git_ready() {
  local fields
  if fields="$(git_readiness false)"; then set_git_report_from_fields "$fields"; REPORT_EXECUTION="COMPLETED"; REPORT_VERDICT="READY"; REPORT_NEXT="Git is ready; run mani run init to validate the dependency/test baseline"
  else set_git_report_from_fields "$fields"; REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; fi
  REPORT_LOCK="$([[ -f uv.lock ]] && echo UNCHANGED || echo MISSING)"; print_summary
}
run_git_prepare() {
  local fields
  if fields="$(git_readiness true)"; then set_git_report_from_fields "$fields"; REPORT_EXECUTION="COMPLETED"; REPORT_VERDICT="READY"; REPORT_NEXT="Git is prepared; run mani run init"
  else set_git_report_from_fields "$fields"; REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; fi
  REPORT_LOCK="$([[ -f uv.lock ]] && echo UNCHANGED || echo MISSING)"; print_summary
}

pre_update_baseline() {
  local fields baseline
  if ! fields="$(git_readiness false)"; then set_git_report_from_fields "$fields"; return 1; fi
  set_git_report_from_fields "$fields"
  REPORT_HEAD_BEFORE="$(git rev-parse HEAD)"; REPORT_HEAD_INVARIANT="NOT_RUN"
  if ! baseline="$(baseline_uv)"; then apply_baseline_fields "$baseline"; return 1; fi
  apply_baseline_fields "$baseline"
  if ! check_git_position_invariant; then REPORT_FINAL="GIT_POSITION_CHANGED"; REPORT_REASON="Git branch or HEAD changed during baseline verification"; return 1; fi
  REPORT_UNEXPECTED_FILES="$(worktree_visible_files)"
  if [[ -n "$REPORT_UNEXPECTED_FILES" ]]; then REPORT_FINAL="UNEXPECTED_BASELINE_CHANGES"; REPORT_WORKTREE_INVARIANT="FAILED"; REPORT_REASON="Baseline verification created Git-visible files"; return 1; fi
  REPORT_WORKTREE_INVARIANT="PASSED"
  return 0
}

run_plan() {
  if ! capability_check; then REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_REASON="Required capabilities are missing"; REPORT_NEXT="Run mani run uv-doctor and fix the reported toolchain/policy issue"; print_summary; return 0; fi
  if ! pre_update_baseline; then REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_NEXT="Run mani run init and fix the reported baseline/Git issue"; REPORT_LOCK="$([[ -f uv.lock ]] && echo UNCHANGED || echo MISSING)"; print_summary; return 0; fi
  local output_file before_status after_status rc=0
  output_file="$(mktemp)"; before_status="$(git status --porcelain --untracked-files=normal)"
  if uv lock --upgrade --dry-run >"$output_file" 2>&1; then :; else rc=$?; fi
  after_status="$(git status --porcelain --untracked-files=normal)"
  check_git_position_invariant || true
  REPORT_EXECUTION="$([[ $rc -eq 0 ]] && echo COMPLETED || echo FAILED)"
  REPORT_VERDICT="$([[ $rc -eq 0 ]] && echo READY || echo FAILED)"
  REPORT_RESOLUTION="$([[ $rc -eq 0 ]] && echo PLAN_COMPLETED || echo PLAN_FAILED)"
  REPORT_PYPROJECT="UNCHANGED"; REPORT_LOCK="UNCHANGED"; REPORT_LOCK_DRIFT="NONE"; REPORT_SNAPSHOT="UNCHANGED"
  REPORT_UNEXPECTED_FILES="$(worktree_visible_files)"
  if [[ "$before_status" == "$after_status" && -z "$REPORT_UNEXPECTED_FILES" && "$REPORT_HEAD_INVARIANT" == "PASSED" ]]; then REPORT_FINAL="CLEAN"; REPORT_WORKTREE_INVARIANT="PASSED"; else REPORT_FINAL="UNEXPECTED_CHANGES"; REPORT_WORKTREE_INVARIANT="FAILED"; fi
  if [[ $rc -ne 0 ]]; then REPORT_REASON="uv lock --upgrade --dry-run failed"; REPORT_NEXT="Inspect the resolver plan output below"
  elif [[ "$REPORT_FINAL" != "CLEAN" ]]; then REPORT_VERDICT="FAILED"; REPORT_REASON="Dry-run unexpectedly changed Git state"; REPORT_NEXT="Inspect Git status before running update"
  else REPORT_NEXT="Review the plan output, then run mani run update"; fi
  print_summary
  log ""; log "Plan Output"; sed 's/^/  /' "$output_file"
  rm -f -- "$output_file"
}

run_deterministic_update() {
  local mode="${1:-all}" selector="${2:-}" tmp before_lock before_pyproject before_pylock after_pylock resolution_rc=0 security_rc=0 resolved_lock_hash final_lock_hash unexpected
  if ! capability_check; then REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_REASON="Required capabilities are missing"; REPORT_NEXT="Run mani run uv-doctor and fix the reported toolchain/policy issue"; print_summary; return 0; fi
  if ! pre_update_baseline; then REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_NEXT="Run mani run init and fix the reported baseline/Git issue"; REPORT_LOCK="$([[ -f uv.lock ]] && echo UNCHANGED || echo MISSING)"; print_summary; return 0; fi

  tmp="$(mktemp -d)"; before_lock="$tmp/uv.lock"; before_pyproject="$tmp/pyproject.toml"; before_pylock="$tmp/before.pylock.toml"; after_pylock="$tmp/after.pylock.toml"
  cp -- uv.lock "$before_lock"; cp -- pyproject.toml "$before_pyproject"
  if uv_export_snapshot "$before_pylock"; then REPORT_SNAPSHOT="UNCHANGED"; else REPORT_SNAPSHOT="FAILED"; fi

  case "$mode" in
    all) uv lock --upgrade || resolution_rc=$? ;;
    package)
      [[ -n "$selector" ]] || { REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_REASON="package is required"; REPORT_NEXT="Use: mani run uv-update-package package=requests"; print_summary; rm -rf -- "$tmp"; return 0; }
      uv lock --upgrade-package "$selector" || resolution_rc=$?
      ;;
    group)
      [[ -n "$selector" ]] || { REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_REASON="group is required"; REPORT_NEXT="Use: mani run uv-update-group group=dev"; print_summary; rm -rf -- "$tmp"; return 0; }
      if ! uv_lock_supports '--upgrade-group'; then resolution_rc=2; REPORT_REASON="Installed uv does not support --upgrade-group"; else uv lock --upgrade-group "$selector" || resolution_rc=$?; fi
      ;;
  esac

  REPORT_PYPROJECT="$(file_state "$before_pyproject" pyproject.toml)"
  REPORT_LOCK="$(file_state "$before_lock" uv.lock)"
  check_git_position_invariant || true
  if [[ $resolution_rc -ne 0 ]]; then
    REPORT_EXECUTION="FAILED"; REPORT_VERDICT="FAILED"; REPORT_RESOLUTION="FAILED"; REPORT_LOCK_DRIFT="NOT_APPLICABLE"
    REPORT_UNEXPECTED_FILES="$(unexpected_update_files)"
    [[ -z "$REPORT_UNEXPECTED_FILES" ]] && REPORT_WORKTREE_INVARIANT="PASSED" || REPORT_WORKTREE_INVARIANT="FAILED"
    REPORT_FINAL="$([[ "$REPORT_LOCK" == CHANGED ]] && echo CHANGED_BY_FAILED_UPDATE || echo CLEAN)"
    REPORT_REASON="${REPORT_REASON:-uv dependency resolution failed}"; REPORT_NEXT="Inspect the resolver error; any produced changes are left in place for diagnosis"
    print_summary; rm -rf -- "$tmp"; return 0
  fi
  REPORT_RESOLUTION="$([[ "$REPORT_LOCK" == CHANGED ]] && echo UPDATED || echo NO_UPDATES)"
  resolved_lock_hash="$(lock_content_hash)"

  REPORT_SYNC="FAILED"; uv_sync_locked && REPORT_SYNC="PASSED"
  uv lock --check >/dev/null 2>&1 && REPORT_LOCK_VALID="VALID" || REPORT_LOCK_VALID="INVALID"
  uv_sync_check >/dev/null 2>&1 && REPORT_ENV_VALID="VALID" || REPORT_ENV_VALID="INVALID"
  REPORT_SECURITY="$(run_uv_audit || security_rc=$?; true)"
  run_tests && REPORT_TESTS="PASSED" || REPORT_TESTS="FAILED"
  check_git_position_invariant || true

  final_lock_hash="$(lock_content_hash)"
  [[ "$resolved_lock_hash" == "$final_lock_hash" ]] && REPORT_LOCK_DRIFT="NONE" || REPORT_LOCK_DRIFT="DETECTED"

  if uv_export_snapshot "$after_pylock"; then
    [[ -f "$before_pylock" ]] && cmp -s "$before_pylock" "$after_pylock" && REPORT_SNAPSHOT="UNCHANGED" || REPORT_SNAPSHOT="CHANGED"
    compute_pylock_diff "$before_pylock" "$after_pylock" || REPORT_SNAPSHOT="FAILED"
  else
    REPORT_SNAPSHOT="FAILED"
  fi

  REPORT_UNEXPECTED_FILES="$(unexpected_update_files)"
  if [[ -z "$REPORT_UNEXPECTED_FILES" ]]; then REPORT_WORKTREE_INVARIANT="PASSED"; else REPORT_WORKTREE_INVARIANT="FAILED"; fi
  if [[ -z "$(worktree_visible_files)" ]]; then REPORT_FINAL="CLEAN"
  elif [[ "$REPORT_WORKTREE_INVARIANT" == "PASSED" ]]; then REPORT_FINAL="CHANGED_BY_UPDATE"
  else REPORT_FINAL="UNEXPECTED_CHANGES"; fi

  REPORT_EXECUTION="COMPLETED"
  if [[ "$REPORT_SYNC" != PASSED || "$REPORT_LOCK_VALID" != VALID || "$REPORT_ENV_VALID" != VALID || "$REPORT_TESTS" != PASSED || "$REPORT_PYPROJECT" != UNCHANGED || "$REPORT_HEAD_INVARIANT" != PASSED || "$REPORT_WORKTREE_INVARIANT" != PASSED || "$REPORT_LOCK_DRIFT" != NONE || "$REPORT_SNAPSHOT" == FAILED || ( "$UV_FLEET_REQUIRE_AUDIT" == true && ( "$REPORT_SECURITY" == NOT_SUPPORTED || "$REPORT_SECURITY" == UNAVAILABLE ) ) || ( "$UV_FLEET_FAIL_ON_AUDIT" == true && "$REPORT_SECURITY" == VULNERABILITIES_FOUND ) ]]; then
    REPORT_VERDICT="FAILED"
    if [[ "$REPORT_WORKTREE_INVARIANT" != PASSED ]]; then REPORT_REASON="Unexpected files changed during dependency maintenance"
    elif [[ "$REPORT_HEAD_INVARIANT" != PASSED ]]; then REPORT_REASON="Git HEAD changed during dependency maintenance"
    elif [[ "$REPORT_LOCK_DRIFT" != NONE ]]; then REPORT_REASON="uv.lock changed after the explicit resolution phase"
    elif [[ "$REPORT_SECURITY" == UNAVAILABLE && "$UV_FLEET_REQUIRE_AUDIT" == true ]]; then REPORT_REASON="Security audit service was unavailable and audit is required"
    else REPORT_REASON="One or more deterministic verification gates failed"; fi
    REPORT_NEXT="Inspect the failed gate and dependency diff; changes are intentionally left in place. Use mani run uv-rollback only if uv.lock is the sole change"
  elif [[ "$REPORT_LOCK" == CHANGED ]]; then
    REPORT_VERDICT="UPDATED"; REPORT_NEXT="Review the dependency diff, then commit uv.lock"
  else
    REPORT_VERDICT="UNCHANGED"; REPORT_NEXT="None"
  fi
  print_summary
  log ""; print_dependency_diff
  [[ -n "$DIFF_TMP" ]] && rm -rf -- "$DIFF_TMP"
  rm -rf -- "$tmp"
}

run_verify() {
  if ! capability_check; then REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_REASON="Required capabilities are missing"; REPORT_NEXT="Run mani run uv-doctor"; print_summary; return 0; fi
  REPORT_LOCK="$([[ -f uv.lock ]] && echo UNCHANGED || echo MISSING)"
  if [[ ! -f uv.lock ]]; then REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_LOCK_VALID="MISSING"; REPORT_REASON="uv.lock is missing"; REPORT_NEXT="Create/commit a lockfile, then rerun init"; print_summary; return 0; fi
  REPORT_BRANCH="$(git_branch)"
  REPORT_HEAD_BEFORE="$(git rev-parse HEAD 2>/dev/null || true)"
  REPORT_SYNC="FAILED"; uv_sync_locked >/dev/null 2>&1 && REPORT_SYNC="PASSED"
  uv lock --check >/dev/null 2>&1 && REPORT_LOCK_VALID="VALID" || REPORT_LOCK_VALID="INVALID"
  uv_sync_check >/dev/null 2>&1 && REPORT_ENV_VALID="VALID" || REPORT_ENV_VALID="INVALID"
  REPORT_SECURITY="$(run_uv_audit || true)"
  run_tests >/dev/null 2>&1 && REPORT_TESTS="PASSED" || REPORT_TESTS="FAILED"
  check_git_position_invariant || true
  REPORT_UNEXPECTED_FILES="$(worktree_visible_files)"
  [[ -z "$REPORT_UNEXPECTED_FILES" ]] && REPORT_WORKTREE_INVARIANT="PASSED" || REPORT_WORKTREE_INVARIANT="FAILED"
  REPORT_LOCK_DRIFT="NONE"
  if [[ "$REPORT_SYNC" == PASSED && "$REPORT_LOCK_VALID" == VALID && "$REPORT_ENV_VALID" == VALID && "$REPORT_TESTS" == PASSED && "$REPORT_HEAD_INVARIANT" == PASSED && "$REPORT_WORKTREE_INVARIANT" == PASSED && ! ( "$UV_FLEET_FAIL_ON_AUDIT" == true && "$REPORT_SECURITY" == VULNERABILITIES_FOUND ) && ! ( "$UV_FLEET_REQUIRE_AUDIT" == true && ( "$REPORT_SECURITY" == NOT_SUPPORTED || "$REPORT_SECURITY" == UNAVAILABLE ) ) ]]; then
    REPORT_EXECUTION="COMPLETED"; REPORT_VERDICT="READY"; REPORT_FINAL="CLEAN"; REPORT_NEXT="Verification passed"
  else
    REPORT_EXECUTION="FAILED"; REPORT_VERDICT="FAILED"; REPORT_FINAL="$([[ "$REPORT_WORKTREE_INVARIANT" == PASSED ]] && echo CLEAN || echo UNEXPECTED_CHANGES)"; REPORT_REASON="One or more verification gates failed"; REPORT_NEXT="Fix the failed validation/test/audit/invariant gate"
  fi
  print_summary
}

run_update_lock_only() {
  if ! capability_check; then REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_REASON="Required capabilities are missing"; REPORT_NEXT="Run mani run uv-doctor"; print_summary; return 0; fi
  if ! pre_update_baseline; then REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_NEXT="Run mani run init first"; REPORT_LOCK="$([[ -f uv.lock ]] && echo UNCHANGED || echo MISSING)"; print_summary; return 0; fi
  local tmp rc=0
  tmp="$(mktemp)"; cp -- uv.lock "$tmp"
  uv lock --upgrade || rc=$?
  REPORT_LOCK="$(file_state "$tmp" uv.lock)"; rm -f -- "$tmp"
  REPORT_PYPROJECT="UNCHANGED"; REPORT_RESOLUTION="$([[ $rc -eq 0 ]] && ([[ "$REPORT_LOCK" == CHANGED ]] && echo UPDATED || echo NO_UPDATES) || echo FAILED)"
  check_git_position_invariant || true
  REPORT_UNEXPECTED_FILES="$(unexpected_update_files)"; [[ -z "$REPORT_UNEXPECTED_FILES" ]] && REPORT_WORKTREE_INVARIANT="PASSED" || REPORT_WORKTREE_INVARIANT="FAILED"
  REPORT_LOCK_DRIFT="NONE"; REPORT_FINAL="$([[ -z "$(worktree_visible_files)" ]] && echo CLEAN || echo CHANGED_BY_UPDATE)"
  if [[ $rc -eq 0 && "$REPORT_HEAD_INVARIANT" == PASSED && "$REPORT_WORKTREE_INVARIANT" == PASSED ]]; then REPORT_EXECUTION="COMPLETED"; REPORT_VERDICT="$([[ "$REPORT_LOCK" == CHANGED ]] && echo UPDATED || echo UNCHANGED)"; REPORT_NEXT="Lock-only update complete. Prefer mani run update when you also want sync/audit/tests"
  else REPORT_EXECUTION="FAILED"; REPORT_VERDICT="FAILED"; REPORT_REASON="Lock-only update failed a resolver or Git invariant gate"; REPORT_NEXT="Inspect Git status and resolver output"; fi
  print_summary
}

run_rollback() {
  require_command git; require_command uv
  local status files
  status="$(git status --porcelain --untracked-files=normal)"
  if [[ -z "$status" ]]; then log "UNCHANGED: repository is already clean"; return 0; fi
  files="$(printf '%s\n' "$status" | sed -E 's/^.. //' | sort -u)"
  if [[ "$files" != "uv.lock" ]]; then
    log "BLOCKED: uv-rollback only runs when uv.lock is the sole Git-visible change"
    log "Changed files:"; printf '%s\n' "$files" | sed 's/^/  /'
    return 0
  fi
  git restore -- uv.lock
  uv_sync_locked
  log "ROLLED_BACK: restored uv.lock from HEAD and synchronized the environment"
}

run_help() {
  cat <<'EOF'
uv-fleet-updater safe workflow

Why use it:
  - prove repositories are healthy before dependency changes;
  - allow only uv.lock to change during normal updates;
  - run locked sync, audit, and pytest consistently across every repo;
  - show exactly which repositories need a person and why.

Remember: init -> plan (optional) -> update -> report

  1. mani run init
     Prepare clean repos and prove the current baseline.

  2. Fix only repositories marked MANUAL_ACTION_REQUIRED.
     Re-run init until they are READY.

  3. mani run plan
     Optional dry-run. Shows proposed dependency resolution without changing uv.lock.

  4. mani run update
     The only normal dependency-update command. It may change uv.lock only.

  5. ./.mani/uv-fleet-report --action update
     Review the fleet result and the repos that need attention.

Safe inspection commands:
  mani run status
  mani run git-status
  mani run python-status
  mani run uv-outdated
  mani run policy
  mani run uv-doctor

Recovery:
  mani run uv-rollback      # only when uv.lock is the sole Git-visible change

Never automate git reset, stash, rebase, push, force-push, or conflict resolution.
Installed guides:
  .mani/uv-fleet-docs/QUICKSTART.md
  .mani/uv-fleet-docs/SAFETY.md
  .mani/uv-fleet-docs/TROUBLESHOOTING.md
  .mani/uv-fleet-AGENTS.md

Have coding agents read the agent guide before allowing mutation.
EOF
}

run_status() {
  local fields
  refresh_project_metadata >/dev/null 2>&1 || true
  if fields="$(git_readiness false)"; then
    set_git_report_from_fields "$fields"; REPORT_EXECUTION="COMPLETED"; REPORT_VERDICT="READY"; REPORT_FINAL="CLEAN"; REPORT_NEXT="Run mani run init to prove the full baseline"
  else
    set_git_report_from_fields "$fields"; REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"
  fi
  REPORT_LOCK="$([[ -f uv.lock ]] && echo UNCHANGED || echo MISSING)"
  REPORT_HEAD_INVARIANT="NOT_RUN"; REPORT_WORKTREE_INVARIANT="$([[ "$(git_worktree_state 2>/dev/null || echo DIRTY)" == CLEAN ]] && echo PASSED || echo FAILED)"
  print_summary
}

run_python_status() {
  require_command uv || return 127
  require_command python3 || return 127
  refresh_project_metadata
  log "Repository: $REPO_NAME"
  log "requires-python: $REPORT_REQUIRES_PYTHON"
  log ".python-version: $REPORT_PYTHON_PIN"
  log "Selected Python: $REPORT_PYTHON_SELECTED"
  log "Pin Required By Fleet: $UV_FLEET_REQUIRE_PYTHON_PIN"
  log "uv: $(uv --version)"
  log "Fleet Minimum uv: $UV_FLEET_MIN_UV_VERSION"
  log "uv Status: $REPORT_UV_VERSION_STATUS"
  log "Repository uv Requirement: $REPORT_UV_REQUIRED_VERSION"
}

run_python_pin() {
  require_command git || return 127
  require_command uv || return 127
  local requested="${version:-${UV_FLEET_PYTHON_VERSION:-}}"
  if [[ -z "$requested" ]]; then
    log "BLOCKED: Python version is required"
    log "Use: mani run python-pin version=3.12"
    return 0
  fi
  if ! is_git_repo || ! is_git_root; then log "BLOCKED: project must be the Git repository root"; return 0; fi
  if ! git_is_clean; then log "BLOCKED: working tree is dirty; python-pin never overwrites an in-progress change"; return 0; fi
  uv python pin "$requested"
  log "CHANGED: .python-version"
  log "Pinned Python: $requested"
  log "Next Action: review and commit .python-version, then run mani run init"
}

run_verify_lowest() {
  require_command git || return 127
  require_command uv || return 127
  if ! pre_update_baseline; then REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_NEXT="Run mani run init first"; print_summary; return 0; fi
  local parent wt rc=0
  parent="$(mktemp -d)"; wt="$parent/worktree"
  if ! git worktree add --quiet --detach "$wt" HEAD; then
    rm -rf -- "$parent"; REPORT_EXECUTION="FAILED"; REPORT_VERDICT="FAILED"; REPORT_REASON="Could not create isolated Git worktree"; REPORT_NEXT="Inspect Git worktree state"; print_summary; return 0
  fi
  (
    cd -- "$wt"
    uv lock --upgrade --resolution lowest-direct
    uv_sync_locked
    bash -c "$UV_FLEET_TEST_COMMAND"
  ) || rc=$?
  git worktree remove --force "$wt" >/dev/null 2>&1 || true
  git worktree prune >/dev/null 2>&1 || true
  rm -rf -- "$parent"
  check_git_position_invariant || true
  REPORT_UNEXPECTED_FILES="$(worktree_visible_files)"; [[ -z "$REPORT_UNEXPECTED_FILES" ]] && REPORT_WORKTREE_INVARIANT="PASSED" || REPORT_WORKTREE_INVARIANT="FAILED"
  REPORT_RESOLUTION="LOWEST_DIRECT"; REPORT_LOCK="UNCHANGED"; REPORT_LOCK_DRIFT="NONE"; REPORT_PYPROJECT="UNCHANGED"
  if [[ $rc -eq 0 && "$REPORT_HEAD_INVARIANT" == PASSED && "$REPORT_WORKTREE_INVARIANT" == PASSED ]]; then REPORT_EXECUTION="COMPLETED"; REPORT_VERDICT="READY"; REPORT_TESTS="PASSED"; REPORT_FINAL="CLEAN"; REPORT_NEXT="Declared lower bounds passed in an isolated worktree"
  else REPORT_EXECUTION="FAILED"; REPORT_VERDICT="FAILED"; REPORT_TESTS="FAILED"; REPORT_FINAL="CLEAN"; REPORT_REASON="Lowest-direct resolution or tests failed in the isolated worktree"; REPORT_NEXT="Review lower dependency bounds in pyproject.toml"; fi
  print_summary
}

run_retry() {
  local action="${report_action:-${UV_FLEET_REPORT_ACTION:-update}}" file verdict reason
  file="$UV_FLEET_REPORT_DIR/latest/$action/$REPO_ID.json"
  [[ -f "$file" ]] || return 0
  read -r verdict reason < <(python3 -S - "$file" <<'PY2'
import json,sys
p=json.load(open(sys.argv[1], encoding="utf-8"))
print(p.get("repository_verdict", "UNKNOWN"), p.get("reason", "").replace("\n", " "))
PY2
  )
  case "$verdict" in
    FAILED|MANUAL_ACTION_REQUIRED) log "$REPO_NAME: $verdict${reason:+ - $reason}" ;;
  esac
}

run_policy() {
  refresh_project_metadata >/dev/null 2>&1 || true
  log "Remote: $UV_FLEET_REMOTE"
  log "Default Branch: $UV_FLEET_DEFAULT_BRANCH"
  log "Require Remote: $UV_FLEET_REQUIRE_REMOTE"
  log "Test Command: $UV_FLEET_TEST_COMMAND"
  log "Require Audit Capability: $UV_FLEET_REQUIRE_AUDIT"
  log "Fail On Audit Findings: $UV_FLEET_FAIL_ON_AUDIT"
  log "Audit Timeout Seconds: $UV_FLEET_AUDIT_TIMEOUT"
  log "Git Network Timeout Seconds: $UV_FLEET_GIT_TIMEOUT"
  log "Fleet Minimum uv: $UV_FLEET_MIN_UV_VERSION"
  log "Repository uv Requirement: $REPORT_UV_REQUIRED_VERSION"
  log "Require Python Pin: $UV_FLEET_REQUIRE_PYTHON_PIN"
  log "requires-python: $REPORT_REQUIRES_PYTHON"
  log "Python Pin: $REPORT_PYTHON_PIN"
  log "Selected Python: $REPORT_PYTHON_SELECTED"
  log "Resolution Strategy: $REPORT_RESOLUTION_STRATEGY"
  log "Pre-release Policy: $REPORT_PRERELEASE_POLICY"
  log "Exclude Newer: $REPORT_COOLDOWN_POLICY"
  log "Index Policy: $REPORT_INDEX_POLICY"
  log "Malware Check: $UV_FLEET_MALWARE_CHECK"
  log "Workspace Mode: $UV_FLEET_WORKSPACE_MODE"
  log "Detected Scope: $(workspace_scope)"
  log "Reports: $UV_FLEET_REPORTS"
  log "Report History: $UV_FLEET_REPORT_HISTORY"
  log "Report Directory: $UV_FLEET_REPORT_DIR"
  log "Run ID: $UV_FLEET_RUN_ID"
}

case "$ACTION" in
  help) run_help ;;
  status) run_status ;;
  init) run_init ;;
  plan) run_plan ;;
  update) run_deterministic_update all ;;
  verify) run_verify ;;
  verify-lowest) run_verify_lowest ;;
  policy) run_policy ;;
  python-status) run_python_status ;;
  python-pin) run_python_pin ;;
  retry) run_retry ;;
  git-ready) require_command git; run_git_ready ;;
  git-prepare) require_command git; run_git_prepare ;;
  git-status)
    require_command git
    if is_git_repo; then
      log "Branch: $(git_branch)"; log "Working Tree: $(git_worktree_state)"; log "Remote: $(choose_remote || echo NONE)"; log "Upstream: $(current_upstream | sed 's/^$/NONE/')"; git status --short
    else log "NOT_GIT"; fi
    ;;
  git-changed) require_command git; if is_git_repo && ! git_is_clean; then git status --short; fi ;;
  cleanup-preview) require_command git; is_git_repo || { error "cleanup requires Git"; exit 2; }; git clean -ndX ;;
  cleanup-interactive) require_command git; is_git_repo || { error "cleanup requires Git"; exit 2; }; git clean -idX ;;
  cleanup) require_command git; is_git_repo || { error "cleanup requires Git"; exit 2; }; git clean -fdX ;;
  uv-outdated) require_command uv; uv tree --outdated --locked ;;
  uv-audit) require_command uv; run_uv_audit true || true ;;
  uv-sbom)
    require_command uv
    if ! uv_export_supports_cyclonedx; then log "NOT_SUPPORTED: installed uv has no CycloneDX export"; exit 0; fi
    sbom_dir="$UV_FLEET_REPORT_DIR/sbom"; mkdir -p -- "$sbom_dir"; sbom_file="$sbom_dir/$REPO_ID.cdx.json"; uv_export_sbom "$sbom_file"; log "SBOM: $sbom_file"
    ;;
  uv-check) require_command uv; uv lock --check; uv_sync_check ;;
  test) require_command uv; run_tests ;;
  uv-update-lock) run_update_lock_only ;;
  uv-update-package) run_deterministic_update package "${package:-${UV_FLEET_PACKAGE:-}}" ;;
  uv-update-group) run_deterministic_update group "${group:-${UV_FLEET_GROUP:-}}" ;;
  uv-sync) require_command uv; uv_sync_locked ;;
  uv-recreate-env) require_command uv; rm -rf -- .venv; uv_sync_locked ;;
  uv-fresh) require_command uv; rm -rf -- .venv; rm -f -- uv.lock; uv lock; uv_sync_locked ;;
  uv-rollback) run_rollback ;;
  uv-diff) require_command git; git --no-pager diff -- pyproject.toml uv.lock ;;
  doctor)
    require_command uv
    refresh_project_metadata >/dev/null 2>&1 || true
    log "uv-fleet-updater: $UV_FLEET_UPDATER_VERSION"; log "uv: $(uv --version)"; log "git: $(git --version 2>/dev/null || echo missing)"; log "python: $(python3 --version 2>/dev/null || echo missing)"
    log "Fleet minimum uv: $UV_FLEET_MIN_UV_VERSION ($REPORT_UV_VERSION_STATUS)"
    log "Repository uv requirement: $REPORT_UV_REQUIRED_VERSION"
    log "requires-python: $REPORT_REQUIRES_PYTHON"; log ".python-version: $REPORT_PYTHON_PIN"; log "Selected Python: $REPORT_PYTHON_SELECTED"
    log "Git Root: $(is_git_repo && is_git_root && echo yes || echo no)"; log "Workspace: $(is_workspace_root && echo yes || echo no)"; log "Workspace Scope: $(workspace_scope)"
    log "pyproject.toml: present"; log "uv.lock: $([[ -f uv.lock ]] && echo present || echo missing)"; log ".venv: $([[ -d .venv ]] && echo present || echo missing)"
    log "uv lock --dry-run: $(uv_lock_supports '--dry-run' && echo supported || echo missing)"; log "pylock export: $(uv_export_supports_pylock && echo supported || echo missing)"; log "uv audit: $(uv_supports_command audit && echo supported || echo not-supported)"; log "CycloneDX export: $(uv_export_supports_cyclonedx && echo supported || echo not-supported)"
    log "Resolution: $REPORT_RESOLUTION_STRATEGY"; log "Pre-releases: $REPORT_PRERELEASE_POLICY"; log "Cooldown: $REPORT_COOLDOWN_POLICY"; log "Index: $REPORT_INDEX_POLICY"
    log "Report Directory: $UV_FLEET_REPORT_DIR"; log "Run ID: $UV_FLEET_RUN_ID"
    ;;
  report)
    report_action_value="${report_action:-${UV_FLEET_REPORT_ACTION:-update}}"; report_file="$UV_FLEET_REPORT_DIR/latest/$report_action_value/$REPO_ID.json"
    if [[ -f "$report_file" ]]; then log "$report_file"; else log "NO_REPORT: $report_action_value"; fi
    ;;
  *) error "unknown action: $ACTION"; exit 2 ;;
esac
