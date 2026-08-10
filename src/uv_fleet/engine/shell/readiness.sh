set_git_report_from_fields() {
  local fields="$1"
  IFS=$'\x1f' read -r REPORT_BRANCH REPORT_INITIAL REPORT_REMOTE_NAME REPORT_DEFAULT_BRANCH REPORT_REMOTE_STATE REPORT_FINAL REPORT_REASON REPORT_NEXT <<< "$fields"
  if [[ "$REPORT_INITIAL" == "NOT_GIT" ]]; then
    REPORT_BRANCH_STATE="UNAVAILABLE"
  elif [[ -n "$REPORT_BRANCH" ]]; then
    REPORT_BRANCH_STATE="NAMED"
  else
    REPORT_BRANCH_STATE="DETACHED"
  fi
}

# Fast capability gate for init. Keep this cheap so developers can rerun init
# repeatedly while repairing repositories. Full uv feature checks belong to update.
init_capability_check() {
  if ! command -v git >/dev/null 2>&1; then
    REPORT_REASON="Git is not installed or not available in PATH"
    REPORT_NEXT="Install Git, then rerun mani run init"
    return 1
  fi
  if ! command -v uv >/dev/null 2>&1; then
    REPORT_REASON="uv is not installed or not available in PATH"
    REPORT_NEXT="Install uv, then rerun mani run init"
    return 1
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    REPORT_REASON="Python 3 is required by UV Fleet's local project inspector"
    REPORT_NEXT="Install Python 3, then rerun mani run init"
    return 1
  fi
  [[ -x "$INSPECTOR" || -f "$INSPECTOR" ]] || {
    REPORT_REASON="UV Fleet's project inspector is missing"
    REPORT_NEXT="Reinstall uv-fleet-updater, then rerun mani run init"
    return 1
  }

  if [[ "$REPORT_UV_VERSION_STATUS" == "NOT_CHECKED" ]]; then
    refresh_init_metadata >/dev/null 2>&1 || true
  fi
  if [[ "$REPORT_UV_VERSION_STATUS" != "COMPATIBLE" ]]; then
    REPORT_REASON="Installed uv does not meet the fleet minimum version ($UV_FLEET_MIN_UV_VERSION)"
    REPORT_NEXT="Upgrade uv, then rerun mani run init"
    return 1
  fi
  if [[ "$UV_FLEET_REQUIRE_PYTHON_PIN" == "true" && -z "$REPORT_PYTHON_PIN" ]]; then
    REPORT_REASON="A .python-version pin is required by fleet policy"
    REPORT_NEXT="Run mani run python-pin version=<version>, review the change, then rerun init"
    return 1
  fi
  return 0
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
  if [[ "$UV_FLEET_REQUIRE_PYTHON_PIN" == "true" && -z "$REPORT_PYTHON_PIN" ]]; then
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
  # init is intentionally a fast readiness/preparation pass. Do not resolve,
  # validate, sync, audit, export, compare dependency state, or run pytest here.
  refresh_init_metadata >/dev/null 2>&1 || true
  REPORT_INIT_LOCKFILE="$([[ -f uv.lock ]] && echo PRESENT || echo MISSING)"
  if [[ "$UV_FLEET_REQUIRE_PYTHON_PIN" == "true" ]]; then
    [[ -z "$REPORT_PYTHON_PIN" ]] && REPORT_INIT_PYTHON_PIN="REQUIRED_MISSING" || REPORT_INIT_PYTHON_PIN="PRESENT"
  else
    [[ -z "$REPORT_PYTHON_PIN" ]] && REPORT_INIT_PYTHON_PIN="OPTIONAL" || REPORT_INIT_PYTHON_PIN="PRESENT"
  fi

  if ! init_capability_check >/dev/null 2>&1; then
    REPORT_INIT_TOOLS="NOT_READY"
    REPORT_EXECUTION="BLOCKED"
    REPORT_VERDICT="MANUAL_ACTION_REQUIRED"
    print_init_summary
    return 0
  fi
  REPORT_INIT_TOOLS="READY"

  # Cheap local Git checks come before any remote/network work so init can give
  # useful feedback immediately and avoid fetching when the repo is locally blocked.
  if ! is_git_repo; then
    REPORT_INITIAL="NOT_GIT"; REPORT_FINAL="NOT_GIT"
    REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"
    REPORT_REASON="Not a Git repository"; REPORT_NEXT="Initialize or clone it with Git, then rerun mani run init"
    print_init_summary; return 0
  fi
  REPORT_BRANCH="$(git_branch)"
  REPORT_INITIAL="$(git_worktree_state)"
  if ! is_git_root; then
    REPORT_FINAL="WRONG_PROJECT_ROOT"
    REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"
    REPORT_REASON="The configured project path is not the Git repository root"; REPORT_NEXT="Point UV Fleet/mani at the Git repository root, then rerun init"
    print_init_summary; return 0
  fi
  if [[ "$REPORT_INITIAL" != "CLEAN" ]]; then
    REPORT_FINAL="DIRTY"
    REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"
    REPORT_REASON="Working tree has local changes"; REPORT_NEXT="Commit, stash, or discard changes; then rerun init"
    print_init_summary; return 0
  fi

  if [[ ! -f uv.lock ]]; then
    REPORT_EXECUTION="BLOCKED"
    REPORT_VERDICT="MANUAL_ACTION_REQUIRED"
    REPORT_REASON="uv.lock is missing"
    REPORT_NEXT="Create and commit the project's uv.lock, then rerun mani run init"
    print_init_summary
    return 0
  fi

  local fields branch_before head_before head_after
  branch_before="$(git_branch)"
  head_before="$(git rev-parse HEAD 2>/dev/null || true)"
  if ! fields="$(git_readiness true)"; then
    set_git_report_from_fields "$fields"
    REPORT_EXECUTION="BLOCKED"
    REPORT_VERDICT="MANUAL_ACTION_REQUIRED"
    print_init_summary
    return 0
  fi
  set_git_report_from_fields "$fields"
  head_after="$(git rev-parse HEAD 2>/dev/null || true)"
  if [[ "$branch_before" != "$REPORT_BRANCH" || "$head_before" != "$head_after" ]]; then
    REPORT_INIT_SAFE_GIT="APPLIED"
  else
    REPORT_INIT_SAFE_GIT="NONE"
  fi

  REPORT_EXECUTION="COMPLETED"
  REPORT_VERDICT="READY"
  REPORT_FINAL="CLEAN"
  REPORT_REASON="Repository satisfies the fast pre-update readiness contract"
  REPORT_NEXT="Ready to update. Optional: mani run plan. To execute: mani run update"
  print_init_summary
}

run_git_ready() {
  local fields
  if fields="$(git_readiness false)"; then set_git_report_from_fields "$fields"; REPORT_EXECUTION="COMPLETED"; REPORT_VERDICT="READY"; REPORT_NEXT="Git is ready; run mani run init for the fast pre-update readiness check"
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

