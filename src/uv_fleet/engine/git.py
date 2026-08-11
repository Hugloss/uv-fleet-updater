from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path

from uv_fleet.core.identity import stable_id
from uv_fleet.core.models.provenance import RepositoryStateFingerprint
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import GitBranchState, RemoteState, WorktreeState
from uv_fleet.engine.command import CommandCancelledError, CommandResult, run_command
from uv_fleet.engine.errors import OperationCancelledError

Cancel = Callable[[], bool] | None


def run(repository: Path, *args: str, timeout: float = 30.0, cancel_requested: Cancel = None) -> CommandResult:
    try:
        return run_command("git", *args, cwd=repository, timeout=timeout, cancel_requested=cancel_requested)
    except CommandCancelledError as exc:
        raise OperationCancelledError(str(exc)) from exc


def is_repository(repository: Path, cancel_requested: Cancel = None) -> bool:
    if not repository.is_dir():
        return False
    return run(repository, "rev-parse", "--is-inside-work-tree", cancel_requested=cancel_requested).returncode == 0


def root(repository: Path, cancel_requested: Cancel = None) -> Path | None:
    result = run(repository, "rev-parse", "--show-toplevel", cancel_requested=cancel_requested)
    return Path(result.stdout).resolve() if result.returncode == 0 and result.stdout else None


def branch(repository: Path, cancel_requested: Cancel = None) -> tuple[GitBranchState, str | None]:
    if not is_repository(repository, cancel_requested):
        return GitBranchState.UNAVAILABLE, None
    result = run(repository, "symbolic-ref", "--quiet", "--short", "HEAD", cancel_requested=cancel_requested)
    return (GitBranchState.NAMED, result.stdout) if result.returncode == 0 and result.stdout else (GitBranchState.DETACHED, None)


def head(repository: Path, cancel_requested: Cancel = None) -> str | None:
    if not is_repository(repository, cancel_requested):
        return None
    result = run(repository, "rev-parse", "HEAD", cancel_requested=cancel_requested)
    return result.stdout if result.returncode == 0 and result.stdout else None


def worktree_state(repository: Path, cancel_requested: Cancel = None) -> WorktreeState:
    if not is_repository(repository, cancel_requested):
        return WorktreeState.NOT_GIT
    result = run(repository, "status", "--porcelain", "--untracked-files=normal", cancel_requested=cancel_requested)
    if result.returncode != 0:
        return WorktreeState.UNKNOWN
    return WorktreeState.CLEAN if not result.stdout else WorktreeState.DIRTY


def changed_files(repository: Path, cancel_requested: Cancel = None) -> list[str]:
    result = run(repository, "status", "--porcelain", "--untracked-files=normal", cancel_requested=cancel_requested)
    if result.returncode != 0:
        return []
    return sorted({line[3:].strip() for line in result.stdout.splitlines() if len(line) >= 4})


def remote_state(repository: Path, *, require_remote: bool, cancel_requested: Cancel = None) -> tuple[str | None, str | None, RemoteState]:
    if not is_repository(repository, cancel_requested):
        return None, None, RemoteState.NOT_CHECKED
    remotes = run(repository, "remote", cancel_requested=cancel_requested)
    names = [line.strip() for line in remotes.stdout.splitlines() if line.strip()] if remotes.returncode == 0 else []
    if not names:
        return None, None, RemoteState.LOCAL_ONLY if require_remote else RemoteState.NO_REMOTE
    remote = "origin" if "origin" in names else names[0]
    upstream = run(repository, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", cancel_requested=cancel_requested)
    if upstream.returncode != 0 or not upstream.stdout:
        return remote, None, RemoteState.NO_UPSTREAM if require_remote else RemoteState.NOT_CHECKED
    counts = run(repository, "rev-list", "--left-right", "--count", f"HEAD...{upstream.stdout}", cancel_requested=cancel_requested)
    if counts.returncode != 0:
        return remote, upstream.stdout, RemoteState.UNAVAILABLE
    try:
        ahead, behind = (int(value) for value in counts.stdout.split())
    except (TypeError, ValueError):
        return remote, upstream.stdout, RemoteState.UNAVAILABLE
    if ahead and behind:
        state = RemoteState.DIVERGED
    elif ahead:
        state = RemoteState.AHEAD
    elif behind:
        state = RemoteState.BEHIND
    else:
        state = RemoteState.UP_TO_DATE
    return remote, upstream.stdout, state


def fingerprint(repository: Path, cancel_requested: Cancel = None) -> RepositoryStateFingerprint:
    branch_state, branch_name = branch(repository, cancel_requested)
    worktree = worktree_state(repository, cancel_requested)
    payload = {
        "head_sha": head(repository, cancel_requested),
        "branch_state": branch_state.value,
        "branch": branch_name,
        "worktree_state": worktree.value,
        "pyproject_sha256": _sha256(repository / "pyproject.toml"),
        "uv_lock_sha256": _sha256(repository / "uv.lock"),
    }
    return RepositoryStateFingerprint(
        state_id=stable_id("state", payload),
        captured_at=utc_now(),
        head_sha=payload["head_sha"],
        branch_state=branch_state,
        branch=branch_name,
        worktree_state=worktree,
        pyproject_sha256=payload["pyproject_sha256"],
        uv_lock_sha256=payload["uv_lock_sha256"],
    )


def _sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
