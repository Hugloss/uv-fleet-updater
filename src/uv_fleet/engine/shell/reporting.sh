json_escape() {
  local s="$1"
  s=${s//\\/\\\\}; s=${s//\"/\\\"}; s=${s//$'\n'/\\n}; s=${s//$'\r'/\\r}; s=${s//$'\t'/\\t}
  printf '%s' "$s"
}


json_string_or_null() {
  local value="${1:-}"
  if [[ -z "$value" ]]; then
    printf 'null'
  else
    printf '"%s"' "$(json_escape "$value")"
  fi
}


capture_repository_state() {
  python3 -S - "$REPO_PATH" <<'PY_REPOSITORY_STATE'
import hashlib,json,pathlib,shutil,subprocess,sys
from datetime import datetime,timezone

root=pathlib.Path(sys.argv[1])

def git(*args):
    if shutil.which("git") is None:
        return ""
    result=subprocess.run(["git",*args],cwd=root,text=True,capture_output=True,check=False)
    return result.stdout.strip() if result.returncode == 0 else ""

def digest(path):
    if not path.is_file():
        return None
    h=hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

inside=bool(git("rev-parse","--is-inside-work-tree"))
head=git("rev-parse","HEAD") or None if inside else None
branch=git("symbolic-ref","--quiet","--short","HEAD") or None if inside else None
if not inside:
    branch_state="UNAVAILABLE"
    worktree="NOT_GIT"
elif branch is None:
    branch_state="DETACHED"
    worktree="CLEAN" if not git("status","--porcelain","--untracked-files=normal") else "DIRTY"
else:
    branch_state="NAMED"
    worktree="CLEAN" if not git("status","--porcelain","--untracked-files=normal") else "DIRTY"
payload={
    "head_sha":head,
    "branch_state":branch_state,
    "branch":branch,
    "worktree_state":worktree,
    "pyproject_sha256":digest(root/"pyproject.toml"),
    "uv_lock_sha256":digest(root/"uv.lock"),
}
canonical=json.dumps(payload,sort_keys=True,separators=(",",":"))
payload["state_id"]="state-"+hashlib.sha256(canonical.encode()).hexdigest()
payload["captured_at"]=datetime.now(timezone.utc).isoformat().replace("+00:00","Z")
print(json.dumps(payload,separators=(",",":")))
PY_REPOSITORY_STATE
}

provenance_json() {
  local finished_at="$1" after_json="$2" policy_id="${3:-}" fleet_json policy_json
  fleet_json="$(json_string_or_null "$UV_FLEET_FLEET_RUN_ID")"
  policy_json="$(json_string_or_null "$policy_id")"
  printf '{"operation_id":"%s","fleet_run_id":%s,"started_at":"%s","finished_at":"%s","repository_id":"%s","policy_id":%s,"before":%s,"after":%s}' \
    "$(json_escape "$UV_FLEET_OPERATION_ID")" "$fleet_json" "$(json_escape "$UV_FLEET_OPERATION_STARTED_AT")" "$(json_escape "$finished_at")" "$(json_escape "$REPOSITORY_ID")" "$policy_json" "$PROVENANCE_BEFORE_JSON" "$after_json"
}

policy_snapshot_json() {
  local workspace="$1" captured_at="$2" values sources policy_id
  values="$(printf '{"remote":"%s","default_branch":"%s","require_remote":%s,"test_command":"%s","require_audit":%s,"fail_on_audit":%s,"audit_timeout_seconds":%d,"git_timeout_seconds":%d,"exclude_newer":%s,"malware_check":%s,"workspace_mode":"%s","workspace_scope":"%s","resolution":"%s","prerelease":"%s","index_policy":"%s","uv_required_version":%s,"min_uv_version":"%s","require_python_pin":%s}' \
    "$(json_escape "$UV_FLEET_REMOTE")" "$(json_escape "$UV_FLEET_DEFAULT_BRANCH")" "$UV_FLEET_REQUIRE_REMOTE" "$(json_escape "$UV_FLEET_TEST_COMMAND")" "$UV_FLEET_REQUIRE_AUDIT" "$UV_FLEET_FAIL_ON_AUDIT" "$UV_FLEET_AUDIT_TIMEOUT" "$UV_FLEET_GIT_TIMEOUT" "$(json_string_or_null "$REPORT_COOLDOWN_POLICY")" "$UV_FLEET_MALWARE_CHECK" "$(json_escape "$UV_FLEET_WORKSPACE_MODE")" "$(json_escape "$workspace")" "$(json_escape "$REPORT_RESOLUTION_STRATEGY")" "$(json_escape "$REPORT_PRERELEASE_POLICY")" "$(json_escape "$REPORT_INDEX_POLICY")" "$(json_string_or_null "$REPORT_UV_REQUIRED_VERSION")" "$(json_escape "$UV_FLEET_MIN_UV_VERSION")" "$UV_FLEET_REQUIRE_PYTHON_PIN")"
  sources="$(printf '{"remote":"FLEET_POLICY","default_branch":"FLEET_POLICY","require_remote":"FLEET_POLICY","test_command":"FLEET_POLICY","require_audit":"FLEET_POLICY","fail_on_audit":"FLEET_POLICY","audit_timeout_seconds":"FLEET_POLICY","git_timeout_seconds":"FLEET_POLICY","exclude_newer":"%s","malware_check":"FLEET_POLICY","workspace_mode":"FLEET_POLICY","workspace_scope":"DERIVED","resolution":"%s","prerelease":"%s","index_policy":"%s","uv_required_version":"%s","min_uv_version":"FLEET_POLICY","require_python_pin":"FLEET_POLICY"}' \
    "$(json_escape "$REPORT_COOLDOWN_SOURCE")" "$(json_escape "$REPORT_RESOLUTION_SOURCE")" "$(json_escape "$REPORT_PRERELEASE_SOURCE")" "$(json_escape "$REPORT_INDEX_SOURCE")" "$(json_escape "$REPORT_UV_REQUIRED_VERSION_SOURCE")")"
  policy_id="$(python3 -S - "$values" "$sources" <<'PY_POLICY_ID'
import hashlib,json,sys
payload={"values":json.loads(sys.argv[1]),"sources":json.loads(sys.argv[2])}
encoded=json.dumps(payload,sort_keys=True,separators=(",",":"),default=str).encode()
print("policy-"+hashlib.sha256(encoded).hexdigest())
PY_POLICY_ID
)"
  printf '{"policy_id":"%s","captured_at":"%s","values":%s,"sources":%s}' "$(json_escape "$policy_id")" "$(json_escape "$captured_at")" "$values" "$sources"
}

display_or() {
  local value="${1:-}" fallback="$2"
  [[ -n "$value" ]] && printf '%s' "$value" || printf '%s' "$fallback"
}

display_branch_value() {
  case "$REPORT_BRANCH_STATE" in
    NAMED) display_or "$REPORT_BRANCH" "Unavailable" ;;
    DETACHED) printf 'Detached HEAD' ;;
    UNAVAILABLE) printf 'Unavailable' ;;
    *) printf 'Not checked' ;;
  esac
}

display_default_branch() {
  if [[ -n "$REPORT_DEFAULT_BRANCH" ]]; then
    printf '%s' "$REPORT_DEFAULT_BRANCH"
  elif [[ "$REPORT_REMOTE_STATE" == "NOT_CHECKED" ]]; then
    printf 'Not checked'
  else
    printf 'Unavailable'
  fi
}

display_remote_name() {
  if [[ -n "$REPORT_REMOTE_NAME" ]]; then
    printf '%s' "$REPORT_REMOTE_NAME"
  elif [[ "$REPORT_REMOTE_STATE" == "NOT_CHECKED" ]]; then
    printf 'Not checked'
  else
    printf 'Not configured'
  fi
}

derive_reason_code() {
  if [[ "$ACTION" == "prepare-review" && "$REPORT_VERDICT" == "UPDATED" ]]; then printf 'REVIEW_PREPARED'; return; fi
  if [[ "$ACTION" == "init" ]]; then
    case "$REPORT_INITIAL" in DIRTY) printf 'DIRTY_WORKTREE'; return ;; esac
    [[ "$REPORT_INIT_LOCKFILE" == "MISSING" ]] && { printf 'UV_LOCK_MISSING'; return; }
    [[ "$REPORT_INIT_TOOLS" != "READY" && "$REPORT_INIT_TOOLS" != "NOT_CHECKED" ]] && { printf 'TOOLING_REQUIRED'; return; }
    case "$REPORT_REMOTE_STATE" in
      AHEAD) printf 'REMOTE_AHEAD'; return ;;
      DIVERGED) printf 'REMOTE_DIVERGED'; return ;;
      UNAVAILABLE|NO_UPSTREAM) printf 'REMOTE_UNAVAILABLE'; return ;;
    esac
  fi
  [[ "$REPORT_TESTS" == "FAILED" ]] && { printf 'TESTS_FAILED'; return; }
  [[ "$REPORT_SECURITY" == "VULNERABILITIES_FOUND" ]] && { printf 'VULNERABILITIES_FOUND'; return; }
  [[ "$REPORT_SECURITY" == "UNAVAILABLE" ]] && { printf 'AUDIT_UNAVAILABLE'; return; }
  [[ "$REPORT_LOCK_DRIFT" != "NONE" && "$REPORT_LOCK_DRIFT" != "NOT_RUN" ]] && { printf 'LOCK_DRIFT'; return; }
  [[ "$REPORT_WORKTREE_INVARIANT" == "FAILED" ]] && { printf 'UNEXPECTED_FILE_CHANGES'; return; }
  [[ "$REPORT_HEAD_INVARIANT" == "FAILED" ]] && { printf 'GIT_POSITION_CHANGED'; return; }
  case "$REPORT_VERDICT" in
    UPDATED) printf 'DEPENDENCIES_UPDATED' ;;
    UNCHANGED) printf 'NO_UPDATES' ;;
    READY) printf 'READY' ;;
    MANUAL_ACTION_REQUIRED) printf 'MANUAL_ACTION_REQUIRED' ;;
    FAILED)
      if [[ "$ACTION" == "update" || "$ACTION" == "verify" ]]; then printf 'VERIFICATION_FAILED'; else printf 'OPERATION_FAILED'; fi
      ;;
    EXCLUDED) printf 'EXCLUDED' ;;
    *) printf 'NOT_CHECKED' ;;
  esac
}

REPORT_EXECUTION="NOT_RUN"; REPORT_VERDICT="UNKNOWN"; REPORT_BRANCH=""; REPORT_BRANCH_STATE="NOT_CHECKED"; REPORT_INITIAL="UNKNOWN"
REPORT_REMOTE_NAME=""; REPORT_DEFAULT_BRANCH=""; REPORT_REMOTE_STATE="NOT_CHECKED"; REPORT_FINAL="UNKNOWN"
REPORT_RESOLUTION="NOT_RUN"; REPORT_PYPROJECT="UNCHANGED"; REPORT_LOCK="MISSING"; REPORT_SNAPSHOT="NOT_RUN"
REPORT_SYNC="NOT_RUN"; REPORT_LOCK_VALID="NOT_RUN"; REPORT_ENV_VALID="NOT_RUN"; REPORT_SECURITY="NOT_RUN"; REPORT_TESTS="NOT_RUN"
REPORT_REASON=""; REPORT_NEXT=""; REPORT_HEAD_BEFORE=""; REPORT_HEAD_AFTER=""; REPORT_PATH=""
REPORT_INIT_PROJECT="READY"; REPORT_INIT_TOOLS="NOT_CHECKED"; REPORT_INIT_LOCKFILE="UNKNOWN"
REPORT_INIT_PYTHON_PIN="OPTIONAL"; REPORT_INIT_SAFE_GIT="NONE"; REPORT_EXCLUSION_REASON=""

write_json_report() {
  [[ "$UV_FLEET_REPORTS" == "true" ]] || return 0
  refresh_project_metadata >/dev/null 2>&1 || true
  local dir file now policy_captured policy_snapshot policy_id git_version uv_version python_version workspace report_action changes_json after_json provenance
  report_action="$ACTION"
  dir="$UV_FLEET_REPORT_DIR/latest/$report_action"
  mkdir -p -- "$dir"
  file="$dir/$REPO_ID.json"
  git_version="$(git --version 2>/dev/null || true)"
  uv_version="$(uv --version 2>/dev/null || true)"
  python_version="$(python3 --version 2>/dev/null || python --version 2>/dev/null || true)"
  workspace="$(workspace_scope)"
  changes_json="$(diff_changes_json)"
  policy_captured="$(utc_now_iso)"
  policy_snapshot="$(policy_snapshot_json "$workspace" "$policy_captured")"
  policy_id="$(json_field "$policy_snapshot" policy_id)"
  after_json="$(capture_repository_state)"
  now="$(utc_now_iso)"
  provenance="$(provenance_json "$now" "$after_json" "$policy_id")"
  {
    printf '{\n'
    printf '  "schema_version": 13,\n'
    printf '  "summary_kind": "operation",\n'
    printf '  "provenance": %s,\n' "$provenance"
    printf '  "action": "%s",\n' "$(json_escape "$report_action")"
    if [[ -n "$UV_FLEET_PACKAGE" ]]; then printf '  "target": {"kind": "dependency", "package": "%s"},\n' "$(json_escape "$UV_FLEET_PACKAGE")"; else printf '  "target": null,\n'; fi
    printf '  "repository": {"repository_id": "%s", "name": "%s", "path": "%s"},\n' "$(json_escape "$REPOSITORY_ID")" "$(json_escape "$REPO_NAME")" "$(json_escape "$REPO_PATH")"
    printf '  "tools": {"uv_fleet_updater": %s, "uv": %s, "uv_status": "%s", "git": %s, "python": %s},\n' \
      "$(json_string_or_null "$UV_FLEET_UPDATER_VERSION")" "$(json_string_or_null "$uv_version")" "$(json_escape "$REPORT_UV_VERSION_STATUS")" "$(json_string_or_null "$git_version")" "$(json_string_or_null "$python_version")"
    printf '  "python": {"requires": %s, "pin": %s, "selected": %s},\n' \
      "$(json_string_or_null "$REPORT_REQUIRES_PYTHON")" "$(json_string_or_null "$REPORT_PYTHON_PIN")" "$(json_string_or_null "$REPORT_PYTHON_SELECTED")"
    printf '  "policy": %s,\n' "$policy_snapshot"
    printf '  "execution_status": "%s",\n' "$(json_escape "$REPORT_EXECUTION")"
    printf '  "repository_verdict": "%s",\n' "$(json_escape "$REPORT_VERDICT")"
    printf '  "reason_code": "%s",\n' "$(derive_reason_code)"
    printf '  "scope": "INCLUDED",\n'
    printf '  "excluded": false,\n'
    printf '  "git": {"branch_state": "%s", "branch": %s, "initial_state": "%s", "remote_name": %s, "default_branch": %s, "remote_state": "%s", "final_state": "%s", "head_before": %s, "head_after": %s, "head_invariant": "%s", "worktree_invariant": "%s", "unexpected_files": [' \
      "$(json_escape "$REPORT_BRANCH_STATE")" "$(json_string_or_null "$REPORT_BRANCH")" "$(json_escape "$REPORT_INITIAL")" "$(json_string_or_null "$REPORT_REMOTE_NAME")" "$(json_string_or_null "$REPORT_DEFAULT_BRANCH")" "$(json_escape "$REPORT_REMOTE_STATE")" "$(json_escape "$REPORT_FINAL")" "$(json_string_or_null "$REPORT_HEAD_BEFORE")" "$(json_string_or_null "$REPORT_HEAD_AFTER")" "$(json_escape "$REPORT_HEAD_INVARIANT")" "$(json_escape "$REPORT_WORKTREE_INVARIANT")"
    local first=true unexpected
    while IFS= read -r unexpected; do
      [[ -n "$unexpected" ]] || continue
      $first || printf ','
      first=false
      printf '"%s"' "$(json_escape "$unexpected")"
    done <<< "$REPORT_UNEXPECTED_FILES"
    printf ']},\n'
    printf '  "dependencies": {"resolution": "%s", "pyproject_toml": "%s", "uv_lock": "%s", "lock_drift": "%s", "standard_snapshot": "%s", "direct_dependency_count": %d, "packages_changed": %d, "direct_changed": %d, "transitive_changed": %d, "added": %d, "removed": %d, "version_changes": %d, "source_changes": %d, "artifact_changes": %d, "artifact_only_changes": %d, "changes": %s},\n' \
      "$(json_escape "$REPORT_RESOLUTION")" "$(json_escape "$REPORT_PYPROJECT")" "$(json_escape "$REPORT_LOCK")" "$(json_escape "$REPORT_LOCK_DRIFT")" "$(json_escape "$REPORT_SNAPSHOT")" "$REPORT_DIRECT_DEPENDENCIES" "$DIFF_CHANGED" "$DIFF_DIRECT_CHANGED" "$DIFF_TRANSITIVE_CHANGED" "$DIFF_ADDED" "$DIFF_REMOVED" "$DIFF_VERSION_CHANGES" "$DIFF_SOURCE_CHANGES" "$DIFF_ARTIFACT_CHANGES" "$DIFF_ARTIFACT_ONLY_CHANGES" "$changes_json"
    printf '  "validation": {"environment_sync": "%s", "lockfile": "%s", "environment": "%s", "security_audit": "%s", "tests": "%s"},\n' \
      "$(json_escape "$REPORT_SYNC")" "$(json_escape "$REPORT_LOCK_VALID")" "$(json_escape "$REPORT_ENV_VALID")" "$(json_escape "$REPORT_SECURITY")" "$(json_escape "$REPORT_TESTS")"
    printf '  "diagnostic": null\n'
    printf '}\n'
  } > "$file"
  REPORT_PATH="$file"
  if [[ "$UV_FLEET_REPORT_HISTORY" == "true" ]]; then
    local history_dir="$UV_FLEET_REPORT_DIR/history/$report_action/$UV_FLEET_REPORT_GROUP_ID"
    mkdir -p -- "$history_dir"
    cp -- "$file" "$history_dir/$REPO_ID.json"
  fi
}
write_init_json_report() {
  [[ "$UV_FLEET_REPORTS" == "true" ]] || return 0
  local dir file now policy_captured policy_snapshot policy_id git_version uv_version python_version workspace after_json provenance
  dir="$UV_FLEET_REPORT_DIR/latest/init"
  mkdir -p -- "$dir"
  file="$dir/$REPO_ID.json"
  git_version="$(git --version 2>/dev/null || true)"
  uv_version="$(uv --version 2>/dev/null || true)"
  python_version="$(python3 --version 2>/dev/null || true)"
  workspace="$(workspace_scope)"
  policy_captured="$(utc_now_iso)"
  policy_snapshot="$(policy_snapshot_json "$workspace" "$policy_captured")"
  policy_id="$(json_field "$policy_snapshot" policy_id)"
  after_json="$(capture_repository_state)"
  now="$(utc_now_iso)"
  provenance="$(provenance_json "$now" "$after_json" "$policy_id")"
  {
    printf '{\n'
    printf '  "schema_version": 13,\n'
    printf '  "summary_kind": "update_readiness",\n'
    printf '  "provenance": %s,\n' "$provenance"
    printf '  "action": "init",\n'
    printf '  "target": null,\n'
    printf '  "repository": {"repository_id": "%s", "name": "%s", "path": "%s"},\n' "$(json_escape "$REPOSITORY_ID")" "$(json_escape "$REPO_NAME")" "$(json_escape "$REPO_PATH")"
    printf '  "execution_status": "%s",\n' "$(json_escape "$REPORT_EXECUTION")"
    printf '  "repository_verdict": "%s",\n' "$(json_escape "$REPORT_VERDICT")"
    printf '  "reason_code": "%s",\n' "$(derive_reason_code)"
    printf '  "scope": "INCLUDED",\n'
    printf '  "excluded": false,\n'
    printf '  "readiness": {"project": "%s", "tools": "%s", "working_tree": "%s", "branch_state": "%s", "branch": %s, "default_branch": %s, "remote_name": %s, "remote_state": "%s", "uv_lock": "%s", "python_pin": "%s", "safe_git_preparation": "%s"},\n' \
      "$(json_escape "$REPORT_INIT_PROJECT")" "$(json_escape "$REPORT_INIT_TOOLS")" "$(json_escape "$REPORT_INITIAL")" "$(json_escape "$REPORT_BRANCH_STATE")" "$(json_string_or_null "$REPORT_BRANCH")" "$(json_string_or_null "$REPORT_DEFAULT_BRANCH")" "$(json_string_or_null "$REPORT_REMOTE_NAME")" "$(json_escape "$REPORT_REMOTE_STATE")" "$(json_escape "$REPORT_INIT_LOCKFILE")" "$(json_escape "$REPORT_INIT_PYTHON_PIN")" "$(json_escape "$REPORT_INIT_SAFE_GIT")"
    printf '  "tools": {"uv_fleet_updater": %s, "uv": %s, "uv_status": "%s", "git": %s, "python": %s},\n' \
      "$(json_string_or_null "$UV_FLEET_UPDATER_VERSION")" "$(json_string_or_null "$uv_version")" "$(json_escape "$REPORT_UV_VERSION_STATUS")" "$(json_string_or_null "$git_version")" "$(json_string_or_null "$python_version")"
    printf '  "python": {"requires": %s, "pin": %s, "selected": null},\n' \
      "$(json_string_or_null "$REPORT_REQUIRES_PYTHON")" "$(json_string_or_null "$REPORT_PYTHON_PIN")"
    printf '  "policy": %s,\n' "$policy_snapshot"
    printf '  "deferred_to_update": ["lock_validation", "environment_sync", "security_audit", "pytest", "dependency_resolution", "dependency_diff"],\n'
    printf '  "diagnostic": null\n'
    printf '}\n'
  } > "$file"
  REPORT_PATH="$file"
  if [[ "$UV_FLEET_REPORT_HISTORY" == "true" ]]; then
    local history_dir="$UV_FLEET_REPORT_DIR/history/init/$UV_FLEET_REPORT_GROUP_ID"
    mkdir -p -- "$history_dir"
    cp -- "$file" "$history_dir/$REPO_ID.json"
  fi
}
print_init_summary() {
  log "Repository: $REPO_NAME"
  log_operation_ids
  log "Execution Status: $REPORT_EXECUTION"
  log "Fleet Scope: INCLUDED"
  log "Update Readiness: $REPORT_VERDICT"
  log ""
  log "Readiness Checks"
  log "  Project: $REPORT_INIT_PROJECT"
  log "  Tools: $REPORT_INIT_TOOLS"
  log "  Working Tree: $REPORT_INITIAL"
  log "  Branch: $(display_branch_value)"
  log "  Default Branch: $(display_default_branch)"
  log "  Remote: $REPORT_REMOTE_STATE"
  log "  uv.lock: $REPORT_INIT_LOCKFILE"
  log "  Python Pin: $REPORT_INIT_PYTHON_PIN"
  log "  Safe Git Preparation: $REPORT_INIT_SAFE_GIT"
  [[ -n "$REPORT_REASON" ]] && { log ""; log "Reason:"; log "  $REPORT_REASON"; }
  [[ -n "$REPORT_NEXT" ]] && { log ""; log "Next Action:"; log "  $REPORT_NEXT"; }
  log ""
  log "Deferred to update"
  log "  Lock validation · environment sync · security audit · pytest · dependency resolution/diff"
  write_init_json_report
  [[ -n "$REPORT_PATH" ]] && { log ""; log "Report: $REPORT_PATH"; }
  return 0
}

write_excluded_json_report() {
  [[ "$UV_FLEET_REPORTS" == "true" ]] || return 0
  local dir file now summary_kind provenance
  dir="$UV_FLEET_REPORT_DIR/latest/$ACTION"
  mkdir -p -- "$dir"
  file="$dir/$REPO_ID.json"
  now="$(utc_now_iso)"
  summary_kind="operation"
  [[ "$ACTION" == "init" ]] && summary_kind="update_readiness"
  provenance="$(provenance_json "$now" "null")"
  {
    printf '{\n'
    printf '  "schema_version": 13,\n'
    printf '  "summary_kind": "%s",\n' "$(json_escape "$summary_kind")"
    printf '  "provenance": %s,\n' "$provenance"
    printf '  "action": "%s",\n' "$(json_escape "$ACTION")"
    if [[ -n "$UV_FLEET_PACKAGE" ]]; then printf '  "target": {"kind": "dependency", "package": "%s"},\n' "$(json_escape "$UV_FLEET_PACKAGE")"; else printf '  "target": null,\n'; fi
    printf '  "repository": {"repository_id": "%s", "name": "%s", "path": "%s"},\n' "$(json_escape "$REPOSITORY_ID")" "$(json_escape "$REPO_NAME")" "$(json_escape "$REPO_PATH")"
    printf '  "execution_status": "SKIPPED",\n'
    printf '  "repository_verdict": "EXCLUDED",\n'
    printf '  "reason_code": "EXCLUDED",\n'
    printf '  "scope": "EXCLUDED",\n'
    printf '  "excluded": true,\n'
    printf '  "exclusion_reason": "%s",\n' "$(json_escape "$REPORT_EXCLUSION_REASON")"
    if [[ "$ACTION" == "init" ]]; then
      printf '  "readiness": {"project": "NOT_CHECKED", "tools": "NOT_CHECKED", "working_tree": "NOT_CHECKED", "branch_state": "NOT_CHECKED", "branch": null, "default_branch": null, "remote_name": null, "remote_state": "NOT_CHECKED", "uv_lock": "NOT_CHECKED", "python_pin": "NOT_CHECKED", "safe_git_preparation": "NONE"},\n'
    fi
    printf '  "diagnostic": null\n'
    printf '}\n'
  } > "$file"
  REPORT_PATH="$file"
}

print_excluded_summary() {
  REPORT_EXCLUSION_REASON="$(exclusion_reason 2>/dev/null || printf 'Excluded by user')"
  log "Repository: $REPO_NAME"
  log_operation_ids
  log "Execution Status: SKIPPED"
  if [[ "$ACTION" == "init" ]]; then
    log "Fleet Scope: EXCLUDED"
    log "Update Readiness: NOT_CHECKED"
    log ""
    log "Readiness Checks"
    log "  Project: NOT_CHECKED"
    log "  Tools: NOT_CHECKED"
    log "  Working Tree: NOT_CHECKED"
    log "  Branch: NOT_CHECKED"
    log "  Default Branch: NOT_CHECKED"
    log "  Remote: NOT_CHECKED"
    log "  uv.lock: NOT_CHECKED"
    log "  Python Pin: NOT_CHECKED"
    log "  Safe Git Preparation: NONE"
  else
    log "Repository Verdict: EXCLUDED"
  fi
  log ""
  log "Reason:"
  log "  $REPORT_EXCLUSION_REASON"
  log ""
  log "Next Action:"
  log "  Include this repository when it should participate in fleet runs again."
  log ""
  log "Checks Performed: NONE"
  write_excluded_json_report
  [[ -n "$REPORT_PATH" ]] && { log ""; log "Report: $REPORT_PATH"; }
}

run_exclude() {
  [[ -f pyproject.toml ]] || { error "exclude must run from a Python repository root"; return 2; }
  local reason="${exclusion_reason:-${UV_FLEET_EXCLUSION_REASON:-Excluded by user}}"
  python3 -S "$EXCLUSIONS_HELPER" exclude --repo "$REPO_PATH" --reason "$reason" >/dev/null
  log "$REPO_NAME: EXCLUDED - $reason"
  log "Future init/plan/update/verify runs will skip this repository completely."
}

run_include() {
  if python3 -S "$EXCLUSIONS_HELPER" include --repo "$REPO_PATH" >/dev/null 2>&1; then
    log "$REPO_NAME: INCLUDED"
  else
    log "$REPO_NAME: ALREADY_INCLUDED"
  fi
}

run_excluded() {
  if is_repo_excluded; then
    REPORT_EXCLUSION_REASON="$(exclusion_reason 2>/dev/null || printf 'Excluded by user')"
    log "$REPO_NAME: EXCLUDED - $REPORT_EXCLUSION_REASON"
  fi
}

print_summary() {
  refresh_project_metadata >/dev/null 2>&1 || true
  log "Repository: $REPO_NAME"
  log_operation_ids
  log "Execution Status: $REPORT_EXECUTION"
  log "Repository Verdict: $REPORT_VERDICT"
  log ""
  log "Git"
  log "  Branch: $(display_branch_value)"
  log "  Initial State: $REPORT_INITIAL"
  log "  Remote Name: $(display_remote_name)"
  log "  Default Branch: $(display_default_branch)"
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
  log "  requires-python: $(display_or "$REPORT_REQUIRES_PYTHON" "Not declared")"
  log "  .python-version: $(display_or "$REPORT_PYTHON_PIN" "Unpinned")"
  log "  Selected Python: $(display_or "$REPORT_PYTHON_SELECTED" "Not checked")"
  log "  uv Minimum: $UV_FLEET_MIN_UV_VERSION"
  log "  uv Status: $REPORT_UV_VERSION_STATUS"
  log "  Repository uv Requirement: $(display_or "$REPORT_UV_REQUIRED_VERSION" "Not configured")"
  log ""
  log "Resolution Policy"
  log "  Strategy: $REPORT_RESOLUTION_STRATEGY"
  log "  Pre-releases: $REPORT_PRERELEASE_POLICY"
  log "  Cooldown: $(display_or "$REPORT_COOLDOWN_POLICY" "None")"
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

