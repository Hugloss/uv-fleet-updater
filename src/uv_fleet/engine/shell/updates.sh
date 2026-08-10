run_plan() {
  if ! capability_check; then REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_REASON="Required capabilities are missing"; REPORT_NEXT="Run mani run uv-doctor and fix the reported toolchain/policy issue"; print_summary; return 0; fi
  if ! pre_update_baseline; then REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_NEXT="Fix the reported baseline/Git issue, then rerun this operation"; REPORT_LOCK="$([[ -f uv.lock ]] && echo UNCHANGED || echo MISSING)"; print_summary; return 0; fi
  local output_file before_status after_status rc=0
  output_file="$(mktemp)"; before_status="$(git status --porcelain --untracked-files=normal)"
  if [[ -n "$UV_FLEET_PACKAGE" ]]; then
    if uv lock --upgrade-package "$UV_FLEET_PACKAGE" --dry-run >"$output_file" 2>&1; then :; else rc=$?; fi
  else
    if uv lock --upgrade --dry-run >"$output_file" 2>&1; then :; else rc=$?; fi
  fi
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
  if ! pre_update_baseline; then REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_NEXT="Fix the reported baseline/Git issue, then rerun this operation"; REPORT_LOCK="$([[ -f uv.lock ]] && echo UNCHANGED || echo MISSING)"; print_summary; return 0; fi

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

run_prepare_review() {
  require_command git
  local status files branch message
  REPORT_BRANCH="$(git_branch)"; REPORT_HEAD_BEFORE="$(git rev-parse HEAD 2>/dev/null || true)"
  status="$(git status --porcelain --untracked-files=normal)"
  files="$(printf '%s\n' "$status" | sed -E 's/^.. //' | sed '/^$/d' | sort -u)"
  if [[ "$files" != "uv.lock" ]]; then
    REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_FINAL="UNEXPECTED_CHANGES"
    REPORT_REASON="Review preparation requires uv.lock to be the only Git-visible change"
    REPORT_NEXT="Resolve or commit unrelated changes, then retry Prepare Review"
    REPORT_UNEXPECTED_FILES="$files"; print_summary; return 0
  fi
  if ! git diff --check -- uv.lock >/dev/null 2>&1; then
    REPORT_EXECUTION="FAILED"; REPORT_VERDICT="FAILED"; REPORT_REASON="uv.lock failed git diff --check"
    REPORT_NEXT="Inspect the lockfile diff before preparing review"; print_summary; return 0
  fi
  branch="${UV_FLEET_REVIEW_BRANCH:-chore/uv-fleet/dependency-update}"
  message="${UV_FLEET_REVIEW_MESSAGE:-chore(deps): update dependencies}"
  if git show-ref --verify --quiet "refs/heads/$branch"; then
    REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_REASON="Review branch already exists"
    REPORT_NEXT="Rename/delete the existing branch or choose another review branch"; print_summary; return 0
  fi
  if ! git switch -c "$branch" >/dev/null 2>&1; then
    REPORT_EXECUTION="FAILED"; REPORT_VERDICT="FAILED"; REPORT_REASON="Could not create review branch"; print_summary; return 0
  fi
  if ! git add -- uv.lock || ! git commit -m "$message" >/dev/null 2>&1; then
    git switch - >/dev/null 2>&1 || true
    git branch -D "$branch" >/dev/null 2>&1 || true
    REPORT_EXECUTION="FAILED"; REPORT_VERDICT="FAILED"; REPORT_REASON="Could not commit the verified dependency change"; print_summary; return 0
  fi
  REPORT_BRANCH="$branch"; REPORT_BRANCH_STATE="NAMED"; REPORT_HEAD_AFTER="$(git rev-parse HEAD 2>/dev/null || true)"
  REPORT_HEAD_INVARIANT="PASSED"; REPORT_WORKTREE_INVARIANT="PASSED"; REPORT_FINAL="CLEAN"; REPORT_LOCK="UNCHANGED"
  REPORT_EXECUTION="COMPLETED"; REPORT_VERDICT="UPDATED"; REPORT_REASON="Review branch and commit prepared locally"
  REPORT_NEXT="Review the commit, then push/open a pull request when ready"
  print_summary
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
  if ! pre_update_baseline; then REPORT_EXECUTION="BLOCKED"; REPORT_VERDICT="MANUAL_ACTION_REQUIRED"; REPORT_NEXT="Fix the reported baseline/Git issue, then rerun this operation"; REPORT_LOCK="$([[ -f uv.lock ]] && echo UNCHANGED || echo MISSING)"; print_summary; return 0; fi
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

