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

REPORT_REQUIRES_PYTHON=""
REPORT_PYTHON_PIN=""
REPORT_PYTHON_SELECTED=""
REPORT_UV_REQUIRED_VERSION=""
REPORT_UV_VERSION_STATUS="NOT_CHECKED"
REPORT_RESOLUTION_STRATEGY="highest"
REPORT_PRERELEASE_POLICY="if-necessary-or-explicit"
REPORT_COOLDOWN_POLICY=""
REPORT_INDEX_POLICY="DEFAULT_OR_USER_CONFIG"
REPORT_RESOLUTION_SOURCE="BUILTIN_DEFAULT"
REPORT_PRERELEASE_SOURCE="BUILTIN_DEFAULT"
REPORT_COOLDOWN_SOURCE="ABSENT"
REPORT_INDEX_SOURCE="AMBIENT_OR_DEFAULT"
REPORT_UV_REQUIRED_VERSION_SOURCE="ABSENT"
REPORT_DIRECT_DEPENDENCIES=0
REPORT_LOCK_DRIFT="NOT_RUN"
REPORT_WORKTREE_INVARIANT="NOT_RUN"
REPORT_HEAD_INVARIANT="NOT_RUN"
REPORT_UNEXPECTED_FILES=""

refresh_project_metadata() {
  local meta pin required index configured_resolution configured_prerelease configured_cooldown current_uv
  meta="$(inspect_project_json 2>/dev/null || printf '{}')"
  REPORT_REQUIRES_PYTHON="$(json_field "$meta" requires_python)"
  pin="$(json_field "$meta" python_pin)"; REPORT_PYTHON_PIN="$pin"
  REPORT_PYTHON_SELECTED="$(python_selected_version)"
  required="$(json_field "$meta" uv_required_version)"; REPORT_UV_REQUIRED_VERSION="$required"
  configured_resolution="$(json_field "$meta" resolution)"
  if [[ -n "$UV_FLEET_RESOLUTION" ]]; then REPORT_RESOLUTION_STRATEGY="$UV_FLEET_RESOLUTION"; REPORT_RESOLUTION_SOURCE="FLEET_POLICY"
  elif [[ -n "${UV_RESOLUTION:-}" ]]; then REPORT_RESOLUTION_STRATEGY="$UV_RESOLUTION"; REPORT_RESOLUTION_SOURCE="UV_ENVIRONMENT"
  elif [[ -n "$configured_resolution" ]]; then REPORT_RESOLUTION_STRATEGY="$configured_resolution"; REPORT_RESOLUTION_SOURCE="PROJECT"
  else REPORT_RESOLUTION_STRATEGY="highest"; REPORT_RESOLUTION_SOURCE="BUILTIN_DEFAULT"; fi
  configured_prerelease="$(json_field "$meta" prerelease)"
  if [[ -n "$UV_FLEET_PRERELEASE" ]]; then REPORT_PRERELEASE_POLICY="$UV_FLEET_PRERELEASE"; REPORT_PRERELEASE_SOURCE="FLEET_POLICY"
  elif [[ -n "${UV_PRERELEASE:-}" ]]; then REPORT_PRERELEASE_POLICY="$UV_PRERELEASE"; REPORT_PRERELEASE_SOURCE="UV_ENVIRONMENT"
  elif [[ -n "$configured_prerelease" ]]; then REPORT_PRERELEASE_POLICY="$configured_prerelease"; REPORT_PRERELEASE_SOURCE="PROJECT"
  else REPORT_PRERELEASE_POLICY="if-necessary-or-explicit"; REPORT_PRERELEASE_SOURCE="BUILTIN_DEFAULT"; fi
  configured_cooldown="$(json_field "$meta" exclude_newer)"
  if [[ -n "$UV_FLEET_EXCLUDE_NEWER" ]]; then REPORT_COOLDOWN_POLICY="$UV_FLEET_EXCLUDE_NEWER"; REPORT_COOLDOWN_SOURCE="FLEET_POLICY"
  elif [[ -n "${UV_EXCLUDE_NEWER:-}" ]]; then REPORT_COOLDOWN_POLICY="$UV_EXCLUDE_NEWER"; REPORT_COOLDOWN_SOURCE="UV_ENVIRONMENT"
  elif [[ -n "$configured_cooldown" ]]; then REPORT_COOLDOWN_POLICY="$configured_cooldown"; REPORT_COOLDOWN_SOURCE="PROJECT"
  else REPORT_COOLDOWN_POLICY=""; REPORT_COOLDOWN_SOURCE="ABSENT"; fi
  index="$(json_field "$meta" index_configured)"
  if [[ "$index" == "true" ]]; then REPORT_INDEX_POLICY="PROJECT_CONFIGURED"; REPORT_INDEX_SOURCE="PROJECT"
  else REPORT_INDEX_POLICY="DEFAULT_OR_USER_CONFIG"; REPORT_INDEX_SOURCE="AMBIENT_OR_DEFAULT"; fi
  [[ -n "$REPORT_UV_REQUIRED_VERSION" ]] && REPORT_UV_REQUIRED_VERSION_SOURCE="PROJECT" || REPORT_UV_REQUIRED_VERSION_SOURCE="ABSENT"
  REPORT_DIRECT_DEPENDENCIES="$(json_field "$meta" direct_dependency_count)"; [[ -n "$REPORT_DIRECT_DEPENDENCIES" ]] || REPORT_DIRECT_DEPENDENCIES=0
  current_uv="$(uv_numeric_version 2>/dev/null || true)"
  if [[ -z "$current_uv" ]]; then REPORT_UV_VERSION_STATUS="MISSING"
  elif version_ge "$current_uv" "$UV_FLEET_MIN_UV_VERSION"; then REPORT_UV_VERSION_STATUS="COMPATIBLE"
  else REPORT_UV_VERSION_STATUS="TOO_OLD"; fi
}

# Fast metadata for init. This intentionally does not ask uv to select Python,
# resolve dependencies, inspect the lockfile, sync an environment, audit, or run tests.
refresh_init_metadata() {
  local meta pin required index configured_resolution configured_prerelease configured_cooldown current_uv
  meta="$(inspect_project_json 2>/dev/null || printf '{}')"
  REPORT_REQUIRES_PYTHON="$(json_field "$meta" requires_python)"
  pin="$(json_field "$meta" python_pin)"; REPORT_PYTHON_PIN="$pin"
  REPORT_PYTHON_SELECTED=""
  required="$(json_field "$meta" uv_required_version)"; REPORT_UV_REQUIRED_VERSION="$required"
  [[ -n "$REPORT_UV_REQUIRED_VERSION" ]] && REPORT_UV_REQUIRED_VERSION_SOURCE="PROJECT" || REPORT_UV_REQUIRED_VERSION_SOURCE="ABSENT"
  configured_resolution="$(json_field "$meta" resolution)"
  if [[ -n "$UV_FLEET_RESOLUTION" ]]; then REPORT_RESOLUTION_STRATEGY="$UV_FLEET_RESOLUTION"; REPORT_RESOLUTION_SOURCE="FLEET_POLICY"
  elif [[ -n "${UV_RESOLUTION:-}" ]]; then REPORT_RESOLUTION_STRATEGY="$UV_RESOLUTION"; REPORT_RESOLUTION_SOURCE="UV_ENVIRONMENT"
  elif [[ -n "$configured_resolution" ]]; then REPORT_RESOLUTION_STRATEGY="$configured_resolution"; REPORT_RESOLUTION_SOURCE="PROJECT"
  else REPORT_RESOLUTION_STRATEGY="highest"; REPORT_RESOLUTION_SOURCE="BUILTIN_DEFAULT"; fi
  configured_prerelease="$(json_field "$meta" prerelease)"
  if [[ -n "$UV_FLEET_PRERELEASE" ]]; then REPORT_PRERELEASE_POLICY="$UV_FLEET_PRERELEASE"; REPORT_PRERELEASE_SOURCE="FLEET_POLICY"
  elif [[ -n "${UV_PRERELEASE:-}" ]]; then REPORT_PRERELEASE_POLICY="$UV_PRERELEASE"; REPORT_PRERELEASE_SOURCE="UV_ENVIRONMENT"
  elif [[ -n "$configured_prerelease" ]]; then REPORT_PRERELEASE_POLICY="$configured_prerelease"; REPORT_PRERELEASE_SOURCE="PROJECT"
  else REPORT_PRERELEASE_POLICY="if-necessary-or-explicit"; REPORT_PRERELEASE_SOURCE="BUILTIN_DEFAULT"; fi
  configured_cooldown="$(json_field "$meta" exclude_newer)"
  if [[ -n "$UV_FLEET_EXCLUDE_NEWER" ]]; then REPORT_COOLDOWN_POLICY="$UV_FLEET_EXCLUDE_NEWER"; REPORT_COOLDOWN_SOURCE="FLEET_POLICY"
  elif [[ -n "${UV_EXCLUDE_NEWER:-}" ]]; then REPORT_COOLDOWN_POLICY="$UV_EXCLUDE_NEWER"; REPORT_COOLDOWN_SOURCE="UV_ENVIRONMENT"
  elif [[ -n "$configured_cooldown" ]]; then REPORT_COOLDOWN_POLICY="$configured_cooldown"; REPORT_COOLDOWN_SOURCE="PROJECT"
  else REPORT_COOLDOWN_POLICY=""; REPORT_COOLDOWN_SOURCE="ABSENT"; fi
  index="$(json_field "$meta" index_configured)"
  if [[ "$index" == "true" ]]; then REPORT_INDEX_POLICY="PROJECT_CONFIGURED"; REPORT_INDEX_SOURCE="PROJECT"
  else REPORT_INDEX_POLICY="DEFAULT_OR_USER_CONFIG"; REPORT_INDEX_SOURCE="AMBIENT_OR_DEFAULT"; fi
  current_uv="$(uv_numeric_version 2>/dev/null || true)"
  if [[ -z "$current_uv" ]]; then REPORT_UV_VERSION_STATUS="MISSING"
  elif version_ge "$current_uv" "$UV_FLEET_MIN_UV_VERSION"; then REPORT_UV_VERSION_STATUS="COMPATIBLE"
  else REPORT_UV_VERSION_STATUS="TOO_OLD"; fi
}

python_baseline_ok() {
  refresh_project_metadata
  [[ "$REPORT_UV_VERSION_STATUS" == "COMPATIBLE" ]] || return 1
  if [[ "$UV_FLEET_REQUIRE_PYTHON_PIN" == "true" && -z "$REPORT_PYTHON_PIN" ]]; then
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
    before = c.get("before") or "-"
    after = c.get("after") or "-"
    flags = ",".join(c.get("changes") or ["METADATA"])
    print("\t".join([c.get("name", ""), c.get("dependency_kind", "transitive"), before, after, flags]))
PY2
}

diff_changes_json() {
  if [[ -n "$DIFF_JSON_FILE" && -f "$DIFF_JSON_FILE" ]]; then
    python3 -S - "$DIFF_JSON_FILE" <<'PY2'
import json,sys
p=json.load(open(sys.argv[1], encoding="utf-8"))
print(json.dumps(p.get("changes", []), separators=(",", ":")))
PY2
  else
    printf '[]\n'
  fi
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

