#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
RUNNER="$ROOT/src/uv_fleet/engine/uv-fleet-updater.sh"
PASS_COUNT=0
pass() { PASS_COUNT=$((PASS_COUNT + 1)); printf 'PASS %02d: %s\n' "$PASS_COUNT" "$1"; }
fail() { printf 'FAIL: %s\n' "$1" >&2; exit 1; }
assert_contains() { [[ "$1" == *"$2"* ]] || fail "expected output to contain: $2\n--- output ---\n$1"; }
assert_file() { [[ -f "$1" ]] || fail "missing file: $1"; }
assert_absent() { [[ ! -e "$1" ]] || fail "expected absent: $1"; }

for script in "$ROOT/install.sh" "$ROOT/uninstall.sh" "$ROOT/doctor.sh" "$ROOT/src/uv_fleet/engine/uv-fleet-updater.sh" "$ROOT/src/uv_fleet/engine/uv-fleet-report" "$ROOT/examples/workflow.sh"; do bash -n "$script"; done
python3 -S -m py_compile "$ROOT/src/uv_fleet/engine/uv-fleet-report.py" "$ROOT/src/uv_fleet/engine/uv-fleet-inspect.py"
pass "shell/python syntax"

python3 - "$ROOT/mani/uv-fleet-updater.yaml" <<'PY'
import sys, yaml
from pathlib import Path
data=yaml.safe_load(Path(sys.argv[1]).read_text())
required={"help","status","excluded","exclude-current","include-current","init","plan","update","verify","verify-lowest","policy","report","retry","python-status","python-pin","git-ready","git-prepare","git-status","git-changed","uv-doctor","uv-outdated","uv-audit","uv-sbom","uv-check","test","uv-update-lock","uv-update-package","uv-update-group","uv-sync","uv-recreate-env","uv-fresh","uv-rollback","uv-diff","cleanup-preview","cleanup-interactive","cleanup"}
assert required <= set(data["tasks"]), sorted(required-set(data["tasks"]))
assert data["env"]["UV_FLEET_DEFAULT_BRANCH"] == "auto"
assert data["env"]["UV_FLEET_REMOTE"] == "auto"
assert data["tasks"]["cleanup-interactive"]["tty"] is True
assert data["specs"]["uv-fleet"]["parallel"] is False
assert data["specs"]["uv-fleet-read"]["parallel"] is True
assert data["tasks"]["init"]["spec"] == "uv-fleet-init"
assert data["specs"]["uv-fleet-init"]["parallel"] is True
assert data["specs"]["uv-fleet-init"]["forks"] == 4
assert data["env"]["UV_FLEET_MIN_UV_VERSION"] == "0.12.3"
assert data["env"]["UV_FLEET_AUDIT_TIMEOUT"] == "20"
assert data["env"]["UV_FLEET_GIT_TIMEOUT"] == "30"
PY
pass "YAML structure and policy defaults"

command -v uv >/dev/null || fail "uv required"
command -v git >/dev/null || fail "git required"
TEST_ROOT="$(mktemp -d)"
trap 'rm -rf -- "$TEST_ROOT"' EXIT
export XDG_STATE_HOME="$TEST_ROOT/state"
export XDG_CONFIG_HOME="$TEST_ROOT/config"
export UV_FLEET_AUDIT_TIMEOUT=1

FAKE_BIN="$TEST_ROOT/fake-bin"; WORKSPACE="$TEST_ROOT/workspace"; mkdir -p "$FAKE_BIN" "$WORKSPACE/repo-a/.git"
cat > "$FAKE_BIN/mani" <<'SH'
#!/usr/bin/env bash
set -Eeuo pipefail
case "${1:-}" in
  --version) echo "mani fake" ;;
  init) cat > mani.yaml <<'YAML'
projects:
  repo-a:
    path: ./repo-a
YAML
    ;;
  check|refresh) ;;
  *) echo "unexpected mani: $*" >&2; exit 2 ;;
esac
SH
chmod +x "$FAKE_BIN/mani"
PATH="$FAKE_BIN:$PATH" "$ROOT/install.sh" "$WORKSPACE" >/dev/null
for f in uv-fleet-updater.yaml uv-fleet-VERSION uv-fleet-updater.sh uv-fleet-inspect.py uv-fleet-report uv-fleet-report.py uv-fleet-AGENTS.md; do assert_file "$WORKSPACE/.mani/$f"; done
grep -Fq -- '- ./.mani/uv-fleet-updater.yaml' "$WORKSPACE/mani.yaml" || fail "missing import"
PATH="$FAKE_BIN:$PATH" "$ROOT/install.sh" "$WORKSPACE" --no-refresh >/dev/null
[[ "$(grep -Fc -- '- ./.mani/uv-fleet-updater.yaml' "$WORKSPACE/mani.yaml")" == 1 ]] || fail "installer not idempotent"
PATH="$FAKE_BIN:$PATH" "$ROOT/uninstall.sh" "$WORKSPACE" >/dev/null
assert_absent "$WORKSPACE/.mani/uv-fleet-updater.sh"
assert_absent "$WORKSPACE/.mani/uv-fleet-inspect.py"
pass "installer/uninstaller idempotency"

mkdir -p "$TEST_ROOT/non-uv"
[[ -z "$(cd "$TEST_ROOT/non-uv" && "$RUNNER" git-status)" ]] || fail "non-uv entry should be silent"
help_out="$(cd "$TEST_ROOT/non-uv" && "$RUNNER" help)"; assert_contains "$help_out" "safe workflow"
pass "automatic pyproject filtering and workspace help"

create_seed_repo() {
  local base="$1" branch="${2:-main}"
  git init --bare -q "$base/remote.git"
  git --git-dir="$base/remote.git" symbolic-ref HEAD "refs/heads/$branch"
  git init -q -b "$branch" "$base/seed"
  (
    cd "$base/seed"; git config user.email test@example.com; git config user.name Test
    cat > pyproject.toml <<'TOML'
[project]
name = "uv-fleet-test"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = []
TOML
    mkdir tests; cat > tests/test_smoke.py <<'PY'
def test_smoke():
    assert True
PY
    cat > .gitignore <<'IGNORE'
.venv/
__pycache__/
*.pyc
.pytest_cache/
IGNORE
    UV_OFFLINE=1 uv lock >/dev/null
    git add .; git commit -qm initial; git remote add origin "$base/remote.git"; git push -qu -u origin "$branch"
  )
}

TRUNK="$TEST_ROOT/trunk"; mkdir -p "$TRUNK"; create_seed_repo "$TRUNK" trunk; git clone -q "$TRUNK/remote.git" "$TRUNK/repo"
(
  cd "$TRUNK/repo"; git config user.email test@example.com; git config user.name Test; git switch -qc feature
  out="$(UV_OFFLINE=1 "$RUNNER" init)"
  assert_contains "$out" "Default Branch: trunk"
  assert_contains "$out" "Update Readiness: READY"
  [[ "$(git branch --show-current)" == trunk ]] || fail "init should switch to discovered trunk"
)
pass "automatic remote default-branch detection"

(
  cd "$TRUNK/repo"; git switch -qc dirty-feature; echo x > local.txt
  out="$(UV_OFFLINE=1 "$RUNNER" init)"; assert_contains "$out" "MANUAL_ACTION_REQUIRED"; assert_contains "$out" "Working tree has local changes"
  [[ "$(git branch --show-current)" == dirty-feature ]] || fail "dirty repo switched branches"
  rm local.txt; git switch -q trunk; git branch -D dirty-feature >/dev/null
)
pass "dirty repository protection"

(
  cd "$TRUNK/seed"; echo '# remote' >> pyproject.toml; git add pyproject.toml; git commit -qm remote; git push -q
)
(
  cd "$TRUNK/repo"; before="$(git rev-parse HEAD)"; out="$(UV_OFFLINE=1 "$RUNNER" init)"; after="$(git rev-parse HEAD)"
  [[ "$before" != "$after" ]] || fail "behind branch not fast-forwarded"
  assert_contains "$out" "Remote: UP_TO_DATE"
)
pass "safe fast-forward preparation"

NOUP="$TEST_ROOT/no-upstream"; git init -q -b main "$NOUP"; (
  cd "$NOUP"; git config user.email test@example.com; git config user.name Test
  cat > pyproject.toml <<'TOML'
[project]
name="noup"
version="0.1.0"
requires-python=">=3.11"
dependencies=[]
TOML
  git add pyproject.toml; git commit -qm init
  git init --bare -q "$TEST_ROOT/noup-remote.git"; git --git-dir="$TEST_ROOT/noup-remote.git" symbolic-ref HEAD refs/heads/main
  git remote add origin "$TEST_ROOT/noup-remote.git"; git push -q origin main
  [[ -z "$(git config --get branch.main.remote || true)" ]] || fail "unexpected upstream before test"
  out="$("$RUNNER" git-ready)"; assert_contains "$out" "NO_UPSTREAM"
  [[ -z "$(git config --get branch.main.remote || true)" ]] || fail "git-ready mutated upstream"
)
pass "git-ready does not configure upstream"

BAD="$TEST_ROOT/bad-ignore"; git clone -q "$TRUNK/remote.git" "$BAD"; (
  cd "$BAD"; git config user.email test@example.com; git config user.name Test
  printf '.venv/\n' > .gitignore; git add .gitignore; git commit -qm badignore; git push -q origin trunk
  rm -rf .venv tests/__pycache__ .pytest_cache
  out="$(UV_OFFLINE=1 "$RUNNER" init)"
  assert_contains "$out" "Update Readiness: READY"
  assert_contains "$out" "Deferred to update"
  [[ ! -e tests/__pycache__ && ! -e .pytest_cache ]] || fail "fast init should not create test/cache files"
)
pass "fast init does not run the dependency/test baseline"
(cd "$TRUNK/seed" && git push -q --force origin trunk)

if [[ "${UV_FLEET_SKIP_REAL_UV:-false}" == "true" ]]; then
  pass "real-uv offline plan/update skipped by policy"
else
  READY="$TEST_ROOT/ready"; git clone -q "$TRUNK/remote.git" "$READY"; (
    cd "$READY"; git config user.email test@example.com; git config user.name Test
    init="$(UV_OFFLINE=1 "$RUNNER" init)"; assert_contains "$init" "Update Readiness: READY"
    hash_before="$(sha256sum uv.lock | awk '{print $1}')"
    plan="$(UV_OFFLINE=1 "$RUNNER" plan)"; assert_contains "$plan" "Resolution: PLAN_COMPLETED"; assert_contains "$plan" "Repository Verdict: READY"
    hash_after="$(sha256sum uv.lock | awk '{print $1}')"; [[ "$hash_before" == "$hash_after" ]] || fail "plan modified uv.lock"
    update="$(UV_OFFLINE=1 "$RUNNER" update)"; assert_contains "$update" "Repository Verdict: UNCHANGED"; assert_contains "$update" "Standard Snapshot: UNCHANGED"; assert_contains "$update" "Tests: PASSED"
    [[ -z "$(git status --porcelain)" ]] || fail "unchanged update dirtied repository"
  )
  pass "non-destructive plan and deterministic unchanged update"
fi

WS="$TEST_ROOT/ws"; mkdir -p "$WS"; cat > "$WS/pyproject.toml" <<'TOML'
[project]
name="workspace-root"
version="0.1.0"
requires-python=">=3.11"
dependencies=[]
[tool.uv.workspace]
members=[]
TOML
out="$(cd "$WS" && "$RUNNER" policy)"; assert_contains "$out" "Policy ID: policy-"; assert_contains "$out" "Detected Scope: ALL_PACKAGES"; assert_contains "$out" "Resolution Strategy:"
pass "workspace auto-detection"

FAKE_UV="$TEST_ROOT/fake-uv"; mkdir -p "$FAKE_UV"
cat > "$FAKE_UV/uv" <<'SH'
#!/usr/bin/env bash
set -Eeuo pipefail
cmd="${1:-}"; shift || true
if [[ -n "${FAKE_UV_LOG:-}" ]]; then printf '%s %s\n' "$cmd" "$*" >> "$FAKE_UV_LOG"; fi
case "$cmd" in
  --version) echo "uv ${FAKE_UV_VERSION:-99.0.0}" ;;
  lock)
    if [[ "${1:-}" == "--help" ]]; then echo "--upgrade --upgrade-package --upgrade-group --check --dry-run"; exit 0; fi
    if [[ "${1:-}" == "--check" ]]; then exit 0; fi
    if printf '%s\n' "$*" | grep -Fq -- '--dry-run'; then echo "Would update example-dep 1.0.0 -> 1.1.0"; exit 0; fi
    if [[ "${1:-}" == "--upgrade" || "${1:-}" == "--upgrade-package" || "${1:-}" == "--upgrade-group" ]]; then sed -i 's/version = "1.0.0"/version = "1.1.0"/' uv.lock; exit 0; fi
    exit 0 ;;
  sync)
    [[ "${1:-}" == "--help" ]] && { echo "--locked --check --all-packages"; exit 0; }
    [[ "${FAKE_UV_DRIFT:-false}" == true ]] && sed -i 's/version = "1.1.0"/version = "1.2.0"/' uv.lock
    exit 0 ;;
  run)
    if [[ -n "${FAKE_UV_RUN_COUNTER:-}" ]]; then
      n=0; [[ -f "$FAKE_UV_RUN_COUNTER" ]] && n="$(cat "$FAKE_UV_RUN_COUNTER")"; n=$((n+1)); echo "$n" > "$FAKE_UV_RUN_COUNTER"
      if [[ "${FAKE_UV_TOUCH_RUN_NUMBER:-0}" == "$n" && -n "${FAKE_UV_TOUCH_FILE:-}" ]]; then echo generated >> "$FAKE_UV_TOUCH_FILE"; fi
      if [[ "${FAKE_UV_COMMIT_RUN_NUMBER:-0}" == "$n" ]]; then git commit --allow-empty -qm "fake test mutation"; fi
      [[ "${FAKE_UV_FAIL_RUN_NUMBER:-0}" == "$n" ]] && exit 1
    fi
    exit 0 ;;
  export)
    if [[ "${1:-}" == "--help" ]]; then echo "pylock.toml cyclonedx1.5 --all-packages"; exit 0; fi
    if printf '%s\n' "$*" | grep -Fq cyclonedx1.5; then echo '{"bomFormat":"CycloneDX"}'; exit 0; fi
    v="$(awk '/^version = "/ {gsub(/"/,"",$3); print $3; exit}' uv.lock)"
    cat <<EOF
lock-version = "1.0"
created-by = "uv"
[[packages]]
name = "example-dep"
version = "$v"
index = "https://pypi.org/simple"
[[packages.wheels]]
name = "example_dep-$v-py3-none-any.whl"
url = "https://files.example/example_dep-$v.whl"
[packages.wheels.hashes]
sha256 = "$v"
EOF
    ;;
  audit)
    [[ "${1:-}" == "--help" ]] && { echo "--frozen --output-format"; exit 0; }
    [[ "${FAKE_UV_AUDIT_UNAVAILABLE:-false}" == true ]] && exit 2
    [[ "${FAKE_UV_AUDIT_FAIL:-false}" == true ]] && exit 1 || exit 0 ;;
  python)
    [[ "${1:-}" == "find" ]] && { [[ "${2:-}" == "--help" ]] && echo "--show-version" || echo "3.12.9"; exit 0; }
    [[ "${1:-}" == "pin" ]] && { echo "${2:-}" > .python-version; exit 0; }
    exit 0 ;;
  tree) exit 0 ;;
esac
exit 0
SH
chmod +x "$FAKE_UV/uv"

make_fake_repo() {
  local base="$1"; mkdir -p "$base"; git init --bare -q "$base/remote.git"; git --git-dir="$base/remote.git" symbolic-ref HEAD refs/heads/main; git init -q -b main "$base/repo"
  (cd "$base/repo"; git config user.email test@example.com; git config user.name Test
   cat > pyproject.toml <<'TOML'
[project]
name="fake"
version="0.1.0"
requires-python=">=3.11"
dependencies=["example-dep>=1"]
TOML
   cat > uv.lock <<'LOCK'
version = 1
revision = 3
requires-python = ">=3.11"
[[package]]
name = "example-dep"
version = "1.0.0"
LOCK
   printf '.venv/\n__pycache__/\n.pytest_cache/\n' > .gitignore
   git add .; git commit -qm initial; git remote add origin "$base/remote.git"; git push -qu -u origin main)
}

FAST_INIT="$TEST_ROOT/fast-init"; make_fake_repo "$FAST_INIT"; (
  cd "$FAST_INIT/repo"
  uv_log="$FAST_INIT/uv-calls.log"
  out="$(PATH="$FAKE_UV:$PATH" FAKE_UV_LOG="$uv_log" "$RUNNER" init)"
  assert_contains "$out" "Update Readiness: READY"
  assert_contains "$out" "uv.lock: PRESENT"
  assert_contains "$out" "Deferred to update"
  [[ "$out" != *"Validation"* ]] || fail "init should not print update validation summary"
  [[ "$out" != *"Dependencies"* ]] || fail "init should not print dependency summary"
  if grep -Eq '^(lock|sync|run|audit|export|python|tree)( |$)' "$uv_log"; then
    echo "Unexpected uv calls during init:" >&2
    cat "$uv_log" >&2
    fail "init invoked dependency/test uv commands"
  fi
  report_path="$(find "$XDG_STATE_HOME" -path '*/latest/init/*.json' -type f | head -n1)"
  assert_file "$report_path"
  python3 - "$report_path" <<'PY_FAST_INIT_JSON'
import json,sys
p=json.load(open(sys.argv[1], encoding='utf-8'))
assert p['summary_kind']=='update_readiness'
assert p['repository_verdict']=='READY'
assert p['readiness']['uv_lock']=='PRESENT'
assert 'tests' not in p
assert 'dependencies' not in p
assert 'pytest' in p['deferred_to_update']
PY_FAST_INIT_JSON
  aggregate="$(UV_FLEET_WORKSPACE_ROOT="$ROOT" "$ROOT/src/uv_fleet/engine/uv-fleet-report" --action init)"
  assert_contains "$aggregate" "Fleet Update Readiness:"
  assert_contains "$aggregate" "Safe Fixes"
)
pass "init is a fast Git/tool readiness pass with no uv baseline work"

MISSING_LOCK="$TEST_ROOT/missing-lock"; make_fake_repo "$MISSING_LOCK"; (
  cd "$MISSING_LOCK/repo"
  git rm -q uv.lock; git commit -qm "remove lock"; git push -q
  uv_log="$MISSING_LOCK/uv-calls.log"
  out="$(PATH="$FAKE_UV:$PATH" FAKE_UV_LOG="$uv_log" "$RUNNER" init)"
  assert_contains "$out" "Update Readiness: MANUAL_ACTION_REQUIRED"
  assert_contains "$out" "uv.lock: MISSING"
  assert_contains "$out" "uv.lock is missing"
  if grep -Eq '^(lock|sync|run|audit|export|python|tree)( |$)' "$uv_log"; then fail "missing-lock init invoked dependency/test uv commands"; fi
)
pass "init blocks quickly when uv.lock is missing"

CHANGED="$TEST_ROOT/changed"; make_fake_repo "$CHANGED"; (
  cd "$CHANGED/repo"
  out="$(PATH="$FAKE_UV:$PATH" "$RUNNER" update)"
  assert_contains "$out" "Repository Verdict: UPDATED"; assert_contains "$out" "Standard Snapshot: CHANGED"; assert_contains "$out" "Lock Drift: NONE"; assert_contains "$out" "Worktree Invariant: PASSED"; assert_contains "$out" "Direct Changed: 1"; assert_contains "$out" "example-dep [direct]: 1.0.0 -> 1.1.0"
  report="$(PATH="$FAKE_UV:$PATH" "$RUNNER" report)"; assert_file "$report"
  python3 - "$report" <<'PY'
import json,sys
p=json.load(open(sys.argv[1])); assert p['repository_verdict']=='UPDATED'; assert p['tools']['uv_fleet_updater']=='41.0.0'; assert p['dependencies']['uv_lock']=='CHANGED'; assert p['dependencies']['packages_changed']==1; assert p['dependencies']['direct_changed']==1; assert p['dependencies']['lock_drift']=='NONE'; assert p['git']['worktree_invariant']=='PASSED'; assert p['policy']['policy_id']==p['provenance']['policy_id']; assert p['policy']['values']['min_uv_version']=='0.12.3'; assert p['policy']['sources']['workspace_scope']=='DERIVED'
PY
)
pass "standardized pylock diff and JSON report"

FAILED="$TEST_ROOT/failed"; make_fake_repo "$FAILED"; (
  cd "$FAILED/repo"; counter="$FAILED/counter"
  out="$(PATH="$FAKE_UV:$PATH" FAKE_UV_RUN_COUNTER="$counter" FAKE_UV_FAIL_RUN_NUMBER=2 "$RUNNER" update)"
  assert_contains "$out" "Repository Verdict: FAILED"; assert_contains "$out" "Tests: FAILED"
  grep -Fq '1.1.0' uv.lock || fail "failed update should preserve changed lock"
  PATH="$FAKE_UV:$PATH" "$RUNNER" uv-rollback >/dev/null
  grep -Fq '1.0.0' uv.lock || fail "rollback did not restore lock"
  [[ -z "$(git status --porcelain)" ]] || fail "rollback should restore clean Git state"
)
pass "failed update preservation and safe rollback"

AUDIT="$TEST_ROOT/audit"; make_fake_repo "$AUDIT"; (
  cd "$AUDIT/repo"
  out="$(PATH="$FAKE_UV:$PATH" FAKE_UV_AUDIT_FAIL=true "$RUNNER" update)"; assert_contains "$out" "Security Audit: VULNERABILITIES_FOUND"; assert_contains "$out" "Repository Verdict: FAILED"
)
pass "post-update audit is a configurable verification gate"

UNEXPECTED="$TEST_ROOT/unexpected"; make_fake_repo "$UNEXPECTED"; (
  cd "$UNEXPECTED/repo"; counter="$UNEXPECTED/counter"
  out="$(PATH="$FAKE_UV:$PATH" FAKE_UV_RUN_COUNTER="$counter" FAKE_UV_TOUCH_RUN_NUMBER=2 FAKE_UV_TOUCH_FILE=generated.txt "$RUNNER" update)"
  assert_contains "$out" "Repository Verdict: FAILED"
  assert_contains "$out" "Worktree Invariant: FAILED"
  assert_contains "$out" "generated.txt"
  [[ -f generated.txt ]] || fail "expected generated tracked-visible file to remain for diagnosis"
)
pass "strict update worktree invariant catches unrelated files"

HEAD_MUTATION="$TEST_ROOT/head-mutation"; make_fake_repo "$HEAD_MUTATION"; (
  cd "$HEAD_MUTATION/repo"; counter="$HEAD_MUTATION/counter"
  init_out="$(PATH="$FAKE_UV:$PATH" FAKE_UV_RUN_COUNTER="$counter" FAKE_UV_COMMIT_RUN_NUMBER=1 "$RUNNER" init)"
  assert_contains "$init_out" "Update Readiness: READY"
  [[ ! -f "$counter" ]] || fail "init unexpectedly ran the configured test command"
  out="$(PATH="$FAKE_UV:$PATH" FAKE_UV_RUN_COUNTER="$counter" FAKE_UV_COMMIT_RUN_NUMBER=1 "$RUNNER" update)"
  assert_contains "$out" "Repository Verdict: MANUAL_ACTION_REQUIRED"
  assert_contains "$out" "HEAD Invariant: FAILED"
  assert_contains "$out" "Git branch or HEAD changed during baseline verification"
)
pass "update baseline catches Git HEAD movement while init stays fast"

DRIFT="$TEST_ROOT/drift"; make_fake_repo "$DRIFT"; (
  cd "$DRIFT/repo"
  out="$(PATH="$FAKE_UV:$PATH" FAKE_UV_DRIFT=true "$RUNNER" update)"
  assert_contains "$out" "Repository Verdict: FAILED"
  assert_contains "$out" "Lock Drift: DETECTED"
)
pass "lock hash drift is detected after resolution"

AUDIT_DOWN="$TEST_ROOT/audit-down"; make_fake_repo "$AUDIT_DOWN"; (
  cd "$AUDIT_DOWN/repo"
  init_out="$(PATH="$FAKE_UV:$PATH" FAKE_UV_AUDIT_UNAVAILABLE=true UV_FLEET_REQUIRE_AUDIT=true "$RUNNER" init)"
  assert_contains "$init_out" "Update Readiness: READY"
  [[ "$init_out" != *"Security Audit"* ]] || fail "init should defer security audit to update"
  out="$(PATH="$FAKE_UV:$PATH" FAKE_UV_AUDIT_UNAVAILABLE=true UV_FLEET_REQUIRE_AUDIT=true "$RUNNER" update)"
  assert_contains "$out" "Security Audit: UNAVAILABLE"
  assert_contains "$out" "Repository Verdict: FAILED"
)
pass "audit unavailability is distinct and enforceable"

OLD_UV="$TEST_ROOT/old-uv"; make_fake_repo "$OLD_UV"; (
  cd "$OLD_UV/repo"
  doctor="$(PATH="$FAKE_UV:$PATH" FAKE_UV_VERSION=0.9.0 "$RUNNER" doctor)"
  assert_contains "$doctor" "TOO_OLD"
  out="$(PATH="$FAKE_UV:$PATH" FAKE_UV_VERSION=0.9.0 "$RUNNER" init)"
  assert_contains "$out" "MANUAL_ACTION_REQUIRED"
)
pass "minimum uv version capability gate"

PYTHON_REPO="$TEST_ROOT/python-policy"; make_fake_repo "$PYTHON_REPO"; (
  cd "$PYTHON_REPO/repo"
  out="$(PATH="$FAKE_UV:$PATH" "$RUNNER" python-status)"
  assert_contains "$out" "requires-python: >=3.11"
  assert_contains "$out" "Selected Python: 3.12.9"
  version=3.12 PATH="$FAKE_UV:$PATH" "$RUNNER" python-pin >/dev/null
  [[ "$(cat .python-version)" == "3.12" ]] || fail "python-pin did not create expected pin"
)
pass "Python baseline inspection and explicit pinning"

DIFF_CASE="$TEST_ROOT/diff-case"; mkdir -p "$DIFF_CASE"
cat > "$DIFF_CASE/pyproject.toml" <<'TOML_DIFF_PROJECT'
[project]
name="diff-case"
version="0.1.0"
requires-python=">=3.11"
dependencies=["directpkg>=1"]
TOML_DIFF_PROJECT
cat > "$DIFF_CASE/before.toml" <<'TOML_DIFF_BEFORE'
lock-version = "1.0"
[[packages]]
name = "directpkg"
version = "1.0.0"
index = "https://old.example/simple"
[[packages.wheels]]
name = "directpkg-1.0.0.whl"
url = "https://old.example/directpkg.whl"
[packages.wheels.hashes]
sha256 = "old"
TOML_DIFF_BEFORE
cat > "$DIFF_CASE/after.toml" <<'TOML_DIFF_AFTER'
lock-version = "1.0"
[[packages]]
name = "directpkg"
version = "1.0.0"
index = "https://new.example/simple"
[[packages.wheels]]
name = "directpkg-1.0.0.whl"
url = "https://new.example/directpkg.whl"
[packages.wheels.hashes]
sha256 = "new"
TOML_DIFF_AFTER
python3 "$ROOT/src/uv_fleet/engine/uv-fleet-inspect.py" diff --repo "$DIFF_CASE" --before "$DIFF_CASE/before.toml" --after "$DIFF_CASE/after.toml" > "$DIFF_CASE/diff.json"
python3 - "$DIFF_CASE/diff.json" <<'PY_DIFF_ASSERT'
import json,sys
p=json.load(open(sys.argv[1]))
assert p['packages_changed']==1
assert p['direct_changed']==1
assert p['transitive_changed']==0
assert p['version_changes']==0
assert p['source_changes']==1
assert p['artifact_changes']==1
assert p['artifact_only_changes']==1
PY_DIFF_ASSERT
pass "dependency diff detects direct/source/artifact-only changes"

LOWEST="$TEST_ROOT/lowest"; make_fake_repo "$LOWEST"; (
  cd "$LOWEST/repo"
  before="$(git status --porcelain)"; before_lock="$(git hash-object uv.lock)"
  out="$(PATH="$FAKE_UV:$PATH" "$RUNNER" verify-lowest)"
  assert_contains "$out" "Repository Verdict: READY"
  [[ "$(git status --porcelain)" == "$before" ]] || fail "verify-lowest dirtied original repo"
  [[ "$(git hash-object uv.lock)" == "$before_lock" ]] || fail "verify-lowest modified original lock"
)
pass "lowest-direct verification runs in isolated worktree"

REPORT_ROOT="$TEST_ROOT/custom-reports"; AGG="$TEST_ROOT/agg"; make_fake_repo "$AGG"; (
  cd "$AGG/repo"; PATH="$FAKE_UV:$PATH" UV_FLEET_REPORT_DIR="$REPORT_ROOT" "$RUNNER" update >/dev/null
  [[ -z "$(git status --porcelain | grep -v 'uv.lock' || true)" ]] || fail "reporting created repo-local files"
)
out="$(python3 -S "$ROOT/src/uv_fleet/engine/uv-fleet-report.py" "$REPORT_ROOT" --action update --format table)"; assert_contains "$out" "Repository"; assert_contains "$out" "UPDATED"
RETRY_REPO="$TEST_ROOT/retry-repo"; make_fake_repo "$RETRY_REPO"; (
  cd "$RETRY_REPO/repo"; counter="$RETRY_REPO/counter"
  PATH="$FAKE_UV:$PATH" UV_FLEET_REPORT_DIR="$REPORT_ROOT" FAKE_UV_RUN_COUNTER="$counter" FAKE_UV_FAIL_RUN_NUMBER=2 "$RUNNER" update >/dev/null
)
retry_file="$TEST_ROOT/retry.txt"
out="$(python3 -S "$ROOT/src/uv_fleet/engine/uv-fleet-report.py" "$REPORT_ROOT" --action update --format table --retry-file "$retry_file")"
assert_contains "$out" "Fleet Verdict: ATTENTION_REQUIRED"
assert_contains "$out" "Repositories: 1"
assert_file "$retry_file"
grep -Fxq repo "$retry_file" || fail "retry file should contain repository needing attention"
pass "external machine-readable reports, fleet verdict, and retry file"

SBOM="$TEST_ROOT/sbom"; make_fake_repo "$SBOM"; (
  cd "$SBOM/repo"; out="$(PATH="$FAKE_UV:$PATH" UV_FLEET_REPORT_DIR="$REPORT_ROOT" "$RUNNER" uv-sbom)"; assert_contains "$out" "SBOM:"; file="${out#SBOM: }"; assert_file "$file"
)
pass "external CycloneDX SBOM export"

EXCLUDED_CASE="$TEST_ROOT/excluded-case"; make_fake_repo "$EXCLUDED_CASE"; (
  cd "$EXCLUDED_CASE/repo"
  call_log="$EXCLUDED_CASE/external-calls.log"
  guard_bin="$EXCLUDED_CASE/guard-bin"; mkdir -p "$guard_bin"
  for command in git uv; do
    cat > "$guard_bin/$command" <<GUARD
#!/usr/bin/env bash
printf '%s\n' "$command" >> "$call_log"
exit 99
GUARD
    chmod +x "$guard_bin/$command"
  done
  UV_FLEET_DB="$EXCLUDED_CASE/uv-fleet.db" "$RUNNER" exclude >/dev/null
  out="$(PATH="$guard_bin:$PATH" UV_FLEET_DB="$EXCLUDED_CASE/uv-fleet.db" UV_FLEET_REPORT_DIR="$EXCLUDED_CASE/reports" "$RUNNER" init)"
  assert_contains "$out" "Fleet Scope: EXCLUDED"
  assert_contains "$out" "Update Readiness: NOT_CHECKED"
  assert_contains "$out" "Checks Performed: NONE"
  [[ ! -s "$call_log" ]] || fail "excluded init called Git or uv"
  report_path="$(find "$EXCLUDED_CASE/reports" -path '*/latest/init/*.json' -type f | head -n1)"
  assert_file "$report_path"
  python3 - "$report_path" <<'PY_EXCLUDED_REPORT'
import json,sys
p=json.load(open(sys.argv[1]))
assert p["repository_verdict"] == "EXCLUDED"
assert p["execution_status"] == "SKIPPED"
assert p["readiness"]["working_tree"] == "NOT_CHECKED"
PY_EXCLUDED_REPORT
  aggregate="$(python3 -S "$ROOT/src/uv_fleet/engine/uv-fleet-report.py" "$EXCLUDED_CASE/reports" --action init --format table)"
  assert_contains "$aggregate" "Fleet Update Readiness: READY_WITH_EXCLUSIONS"
  assert_contains "$aggregate" "Checked: 0"
  assert_contains "$aggregate" "EXCLUDED: 1"
  UV_FLEET_DB="$EXCLUDED_CASE/uv-fleet.db" "$RUNNER" include >/dev/null
)
pass "excluded repositories are visible but never inspected by init"

CLEAN="$TEST_ROOT/cleanup"; mkdir -p "$CLEAN"; (
  cd "$CLEAN"; git init -q -b main; git config user.email test@example.com; git config user.name Test
  cat > pyproject.toml <<'TOML'
[project]
name="cleanup"
version="0.1.0"
requires-python=">=3.11"
dependencies=[]
TOML
  printf '.venv/\n__pycache__/\n' > .gitignore; git add pyproject.toml .gitignore; git commit -qm initial
  mkdir -p .venv src/__pycache__; echo cache > src/__pycache__/x.pyc; echo keep > notes.txt
  preview="$("$RUNNER" cleanup-preview)"; assert_contains "$preview" "Would remove .venv/"
  "$RUNNER" cleanup >/dev/null; assert_absent .venv; assert_absent src/__pycache__; assert_file notes.txt
)
pass "Git-native ignored-only cleanup"

printf '\nAll %d tests passed.\n' "$PASS_COUNT"
