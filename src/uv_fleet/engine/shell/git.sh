is_git_repo() { git rev-parse --is-inside-work-tree >/dev/null 2>&1; }
is_git_root() {
  local top
  top="$(git rev-parse --show-toplevel 2>/dev/null || true)"
  [[ -n "$top" && "$(cd -- "$top" && pwd -P)" == "$REPO_PATH" ]]
}

git_branch() {
  git branch --show-current 2>/dev/null || true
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
    printf '\x1fNOT_GIT\x1f\x1f\x1fUNAVAILABLE\x1fNOT_GIT\x1fNot a Git repository\x1fInitialize or clone it with Git\n'
    return 1
  fi
  if ! is_git_root; then
    printf '%s\x1f%s\x1f\x1f\x1fNOT_CHECKED\x1fWRONG_PROJECT_ROOT\x1fmani project path is not the Git repository root\x1fPoint the mani project at the Git repository root\n' "$branch" "$initial"
    return 1
  fi
  if [[ "$initial" != "CLEAN" ]]; then
    printf '%s\x1f%s\x1f\x1f\x1fNOT_CHECKED\x1fDIRTY\x1fWorking tree has local changes\x1fCommit, stash, or discard changes; then rerun init\n' "$branch" "$initial"
    return 1
  fi

  remote_name="$(choose_remote || true)"
  if [[ -z "$remote_name" ]]; then
    if [[ "$UV_FLEET_REQUIRE_REMOTE" == "true" ]]; then
      printf '%s\x1f%s\x1f\x1f\x1fNO_REMOTE\x1fCLEAN\x1fNo unambiguous Git remote was found\x1fConfigure a remote or set UV_FLEET_REMOTE, then rerun init\n' "$branch" "$initial"
      return 1
    fi
    default_branch="$(choose_default_branch "" || true)"
    [[ -n "$default_branch" ]] || {
      printf '%s\x1f%s\x1f\x1f\x1fLOCAL_ONLY\x1fCLEAN\x1fNo default branch could be determined\x1fSet UV_FLEET_DEFAULT_BRANCH and rerun init\n' "$branch" "$initial"
      return 1
    }
    if [[ "$branch" != "$default_branch" ]]; then
      if [[ "$prepare" == "true" ]] && ensure_default_branch "" "$default_branch"; then branch="$default_branch"; else
        printf '%s\x1f%s\x1f\x1f%s\x1fLOCAL_ONLY\x1fCLEAN\x1fRepository is not on its default branch\x1fSwitch to %s or run mani run init\n' "$branch" "$initial" "$default_branch" "$default_branch"
        return 1
      fi
    fi
    printf '%s\x1f%s\x1f\x1f%s\x1fLOCAL_ONLY\x1fCLEAN\x1f\x1f\n' "$branch" "$initial" "$default_branch"
    return 0
  fi

  if fetch_remote "$remote_name"; then
    :
  else
    fetch_rc=$?
    if [[ "$fetch_rc" -eq 124 ]]; then
      printf '%s\x1f%s\x1f%s\x1f\x1fUNAVAILABLE\x1fCLEAN\x1fGit fetch timed out after %s seconds\x1fCheck remote/network/authentication or increase UV_FLEET_GIT_TIMEOUT, then rerun init\n' "$branch" "$initial" "$remote_name" "$UV_FLEET_GIT_TIMEOUT"
    else
      printf '%s\x1f%s\x1f%s\x1f\x1fUNAVAILABLE\x1fCLEAN\x1fFailed to fetch remote %s\x1fFix authentication/network access and rerun init\n' "$branch" "$initial" "$remote_name" "$remote_name"
    fi
    return 1
  fi

  default_branch="$(choose_default_branch "$remote_name" || true)"
  if [[ -z "$default_branch" ]]; then
    printf '%s\x1f%s\x1f%s\x1f\x1fNO_DEFAULT_BRANCH\x1fCLEAN\x1fCould not determine the remote default branch\x1fSet UV_FLEET_DEFAULT_BRANCH explicitly and rerun init\n' "$branch" "$initial" "$remote_name"
    return 1
  fi

  if [[ "$branch" != "$default_branch" ]]; then
    if [[ "$prepare" == "true" ]]; then
      if ! ensure_default_branch "$remote_name" "$default_branch"; then
        printf '%s\x1f%s\x1f%s\x1f%s\x1fNOT_CHECKED\x1fCLEAN\x1fCould not switch to %s\x1fSwitch to the default branch manually and rerun init\n' "$branch" "$initial" "$remote_name" "$default_branch" "$default_branch"
        return 1
      fi
      branch="$default_branch"
    else
      printf '%s\x1f%s\x1f%s\x1f%s\x1fNOT_CHECKED\x1fCLEAN\x1fRepository is not on the default branch\x1fRun mani run init to switch clean repositories safely\n' "$branch" "$initial" "$remote_name" "$default_branch"
      return 1
    fi
  fi

  upstream="$(current_upstream)"
  expected_upstream="$remote_name/$default_branch"
  if [[ -z "$upstream" && "$prepare" == "true" ]]; then
    upstream="$(ensure_upstream "$branch" "$remote_name" || true)"
  fi
  if [[ -z "$upstream" ]]; then
    printf '%s\x1f%s\x1f%s\x1f%s\x1fNO_UPSTREAM\x1fCLEAN\x1fDefault branch has no upstream\x1fRun mani run init to configure %s safely\n' "$branch" "$initial" "$remote_name" "$default_branch" "$expected_upstream"
    return 1
  fi
  if [[ "$upstream" != "$expected_upstream" ]]; then
    printf '%s\x1f%s\x1f%s\x1f%s\x1fWRONG_UPSTREAM\x1fCLEAN\x1fDefault branch tracks %s instead of %s\x1fFix the upstream mapping and rerun init\n' "$branch" "$initial" "$remote_name" "$default_branch" "$upstream" "$expected_upstream"
    return 1
  fi

  rstate="$(remote_state "$upstream" || true)"
  case "$rstate" in
    UP_TO_DATE)
      printf '%s\x1f%s\x1f%s\x1f%s\x1fUP_TO_DATE\x1fCLEAN\x1f\x1f\n' "$branch" "$initial" "$remote_name" "$default_branch"
      return 0
      ;;
    BEHIND)
      if [[ "$prepare" == "true" ]] && git merge --ff-only "$upstream" >/dev/null 2>&1; then
        printf '%s\x1f%s\x1f%s\x1f%s\x1fUP_TO_DATE\x1fCLEAN\x1f\x1f\n' "$branch" "$initial" "$remote_name" "$default_branch"
        return 0
      fi
      printf '%s\x1f%s\x1f%s\x1f%s\x1fBEHIND\x1fCLEAN\x1fLocal default branch is behind %s\x1fRun mani run init to fast-forward it safely\n' "$branch" "$initial" "$remote_name" "$default_branch" "$upstream"
      return 1
      ;;
    AHEAD)
      printf '%s\x1f%s\x1f%s\x1f%s\x1fAHEAD\x1fCLEAN\x1fLocal default branch contains unpushed commits\x1fReview/push the commits manually, then rerun init\n' "$branch" "$initial" "$remote_name" "$default_branch"
      return 1
      ;;
    DIVERGED)
      printf '%s\x1f%s\x1f%s\x1f%s\x1fDIVERGED\x1fCLEAN\x1fLocal and remote default branches have diverged\x1fResolve divergence manually, then rerun init\n' "$branch" "$initial" "$remote_name" "$default_branch"
      return 1
      ;;
    *)
      printf '%s\x1f%s\x1f%s\x1f%s\x1fUNAVAILABLE\x1fCLEAN\x1fUnable to compare local and upstream branches\x1fRepair Git upstream state and rerun init\n' "$branch" "$initial" "$remote_name" "$default_branch"
      return 1
      ;;
  esac
}

