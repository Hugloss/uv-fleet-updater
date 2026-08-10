# Exclusion is a fleet policy gate, not a readiness check. An excluded repository
# is reported for visibility and then skipped before any project/Git/uv inspection.
case "$ACTION" in
  help|exclude|include|excluded) ;;
  *)
    if is_repo_excluded; then
      print_excluded_summary
      exit 0
    fi
    # mani may contain non-Python projects. Keep them silent so omit_empty_rows works.
    [[ -f pyproject.toml ]] || exit 0
    PROVENANCE_BEFORE_JSON="$(capture_repository_state)"
    ;;
esac

case "$ACTION" in
  help) run_help ;;
  exclude) run_exclude ;;
  include) run_include ;;
  excluded) run_excluded ;;
  status) run_status ;;
  init) run_init ;;
  plan) run_plan ;;
  update) if [[ -n "$UV_FLEET_PACKAGE" ]]; then run_deterministic_update package "$UV_FLEET_PACKAGE"; else run_deterministic_update all; fi ;;
  verify) run_verify ;;
  prepare-review) run_prepare_review ;;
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
      branch_value="$(git_branch)"; remote_value="$(choose_remote || true)"; upstream_value="$(current_upstream)"
      log "Branch: $(display_or "$branch_value" "Detached HEAD")"; log "Working Tree: $(git_worktree_state)"; log "Remote: $(display_or "$remote_value" "Not configured")"; log "Upstream: $(display_or "$upstream_value" "Not configured")"; git status --short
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
    log "uv-fleet-updater: $(display_or "$UV_FLEET_UPDATER_VERSION" "Unknown")"; log "uv: $(uv --version)"; log "git: $(git --version 2>/dev/null || echo missing)"; log "python: $(python3 --version 2>/dev/null || echo missing)"
    log "Fleet minimum uv: $UV_FLEET_MIN_UV_VERSION ($REPORT_UV_VERSION_STATUS)"
    log "Repository uv requirement: $(display_or "$REPORT_UV_REQUIRED_VERSION" "Not configured")"
    log "requires-python: $(display_or "$REPORT_REQUIRES_PYTHON" "Not declared")"; log ".python-version: $(display_or "$REPORT_PYTHON_PIN" "Unpinned")"; log "Selected Python: $(display_or "$REPORT_PYTHON_SELECTED" "Not checked")"
    log "Git Root: $(is_git_repo && is_git_root && echo yes || echo no)"; log "Workspace: $(is_workspace_root && echo yes || echo no)"; log "Workspace Scope: $(workspace_scope)"
    log "pyproject.toml: present"; log "uv.lock: $([[ -f uv.lock ]] && echo present || echo missing)"; log ".venv: $([[ -d .venv ]] && echo present || echo missing)"
    log "uv lock --dry-run: $(uv_lock_supports '--dry-run' && echo supported || echo missing)"; log "pylock export: $(uv_export_supports_pylock && echo supported || echo missing)"; log "uv audit: $(uv_supports_command audit && echo supported || echo not-supported)"; log "CycloneDX export: $(uv_export_supports_cyclonedx && echo supported || echo not-supported)"
    log "Resolution: $REPORT_RESOLUTION_STRATEGY"; log "Pre-releases: $REPORT_PRERELEASE_POLICY"; log "Cooldown: $(display_or "$REPORT_COOLDOWN_POLICY" "None")"; log "Index: $REPORT_INDEX_POLICY"
    log "Report Directory: $UV_FLEET_REPORT_DIR"; log_operation_ids
    ;;
  report)
    report_action_value="${report_action:-${UV_FLEET_REPORT_ACTION:-update}}"; report_file="$UV_FLEET_REPORT_DIR/latest/$report_action_value/$REPO_ID.json"
    if [[ -f "$report_file" ]]; then log "$report_file"; else log "NO_REPORT: $report_action_value"; fi
    ;;
  *) error "unknown action: $ACTION"; exit 2 ;;
esac
