run_help() {
  cat <<'EOF'
uv-fleet-updater safe workflow

Why use it:
  - quickly prepare repositories for dependency maintenance;
  - allow only uv.lock to change during normal updates;
  - run locked validation, audit, and pytest during update;
  - show exactly which repositories need a person and why.

Remember: init -> plan (optional) -> update -> report

  1. mani run init
     Fast readiness loop. Checks tools, clean Git state, default branch, remote sync,
     uv.lock presence, and Python-pin policy. It may safely switch/fast-forward Git.
     It does NOT validate/resolve uv.lock, sync environments, audit, export, or run pytest.

  2. Decide the fleet scope.
     Fix repositories that should participate, or exclude repositories you intentionally do not
     want UV Fleet to inspect. Excluded repositories remain visible but are never checked.

     From a repository: mani run exclude-current
     Direct CLI:          uv-fleet exclude /path/to/repo --reason "Legacy / not maintained"
     Review exclusions:   mani run excluded

     Re-run init until every INCLUDED repository is READY.

  3. mani run plan
     Optional full preflight + resolver dry-run. This can perform baseline validation/tests.

  4. mani run update
     Full deterministic update: baseline, resolution, locked sync, audit, pytest, diff/report.
     During a normal update only uv.lock may change.

  5. ./.mani/uv-fleet-report --action update
     Review the fleet result and the repos that need attention.

Fleet scope commands:
  mani run excluded
  mani run exclude-current
  mani run include-current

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
    set_git_report_from_fields "$fields"; REPORT_EXECUTION="COMPLETED"; REPORT_VERDICT="READY"; REPORT_FINAL="CLEAN"; REPORT_NEXT="Run mani run init to prepare and confirm fast update readiness"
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
  log "requires-python: $(display_or "$REPORT_REQUIRES_PYTHON" "Not declared")"
  log ".python-version: $(display_or "$REPORT_PYTHON_PIN" "Unpinned")"
  log "Selected Python: $(display_or "$REPORT_PYTHON_SELECTED" "Not checked")"
  log "Pin Required By Fleet: $UV_FLEET_REQUIRE_PYTHON_PIN"
  log "uv: $(uv --version)"
  log "Fleet Minimum uv: $UV_FLEET_MIN_UV_VERSION"
  log "uv Status: $REPORT_UV_VERSION_STATUS"
  log "Repository uv Requirement: $(display_or "$REPORT_UV_REQUIRED_VERSION" "Not configured")"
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
  if ! pre_update_baseline; then REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_NEXT="Fix the reported baseline/Git issue, then rerun this operation"; print_summary; return 0; fi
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
  local action="${report_action:-${UV_FLEET_REPORT_ACTION:-update}}" file verdict reason_code
  file="$UV_FLEET_REPORT_DIR/latest/$action/$REPO_ID.json"
  [[ -f "$file" ]] || return 0
  read -r verdict reason_code < <(python3 -S - "$file" <<'PY2'
import json,sys
p=json.load(open(sys.argv[1], encoding="utf-8"))
print(p.get("repository_verdict", "UNKNOWN"), p.get("reason_code", "NOT_CHECKED"))
PY2
  )
  case "$verdict" in
    FAILED|MANUAL_ACTION_REQUIRED) log "$REPO_NAME: $verdict - $reason_code" ;;
  esac
}

run_policy() {
  local scope snapshot
  refresh_project_metadata >/dev/null 2>&1 || true
  scope="$(workspace_scope)"
  snapshot="$(policy_snapshot_json "$scope" "$(utc_now_iso)")"
  log "Policy ID: $(json_field "$snapshot" policy_id)"
  log "Remote: $UV_FLEET_REMOTE"
  log "Default Branch: $UV_FLEET_DEFAULT_BRANCH"
  log "Require Remote: $UV_FLEET_REQUIRE_REMOTE"
  log "Test Command: $UV_FLEET_TEST_COMMAND"
  log "Require Audit Capability: $UV_FLEET_REQUIRE_AUDIT"
  log "Fail On Audit Findings: $UV_FLEET_FAIL_ON_AUDIT"
  log "Audit Timeout Seconds: $UV_FLEET_AUDIT_TIMEOUT"
  log "Git Network Timeout Seconds: $UV_FLEET_GIT_TIMEOUT"
  log "Fleet Minimum uv: $UV_FLEET_MIN_UV_VERSION"
  log "Repository uv Requirement: $(display_or "$REPORT_UV_REQUIRED_VERSION" "Not configured")"
  log "Require Python Pin: $UV_FLEET_REQUIRE_PYTHON_PIN"
  log "requires-python: $(display_or "$REPORT_REQUIRES_PYTHON" "Not declared")"
  log "Python Pin: $(display_or "$REPORT_PYTHON_PIN" "Unpinned")"
  log "Selected Python: $(display_or "$REPORT_PYTHON_SELECTED" "Not checked")"
  log "Resolution Strategy: $REPORT_RESOLUTION_STRATEGY ($REPORT_RESOLUTION_SOURCE)"
  log "Pre-release Policy: $REPORT_PRERELEASE_POLICY ($REPORT_PRERELEASE_SOURCE)"
  log "Exclude Newer: $(display_or "$REPORT_COOLDOWN_POLICY" "None") ($REPORT_COOLDOWN_SOURCE)"
  log "Index Policy: $REPORT_INDEX_POLICY ($REPORT_INDEX_SOURCE)"
  log "Malware Check: $UV_FLEET_MALWARE_CHECK"
  log "Workspace Mode: $UV_FLEET_WORKSPACE_MODE"
  log "Detected Scope: $scope"
  log "Reports: $UV_FLEET_REPORTS"
  log "Report History: $UV_FLEET_REPORT_HISTORY"
  log "Report Directory: $UV_FLEET_REPORT_DIR"
  log_operation_ids
}
