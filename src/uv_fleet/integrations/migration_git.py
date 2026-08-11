from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from uv_fleet.core.errors import MigrationPreconditionFailed
from uv_fleet.engine.command import CommandCancelledError, run_command
from uv_fleet.engine.errors import OperationCancelledError

Cancel = Callable[[], bool] | None


@dataclass(frozen=True, slots=True)
class MigrationCommit:
    branch: str
    commit: str | None
    output: tuple[str, ...]


def changed_files(repository: Path, cancel_requested: Cancel = None) -> list[str]:
    try:
        result = run_command(
            "git", "status", "--porcelain", cwd=repository, timeout=30.0,
            cancel_requested=cancel_requested,
        )
    except CommandCancelledError as exc:
        raise OperationCancelledError(str(exc)) from exc
    if result.returncode != 0:
        raise MigrationPreconditionFailed("Adopt UV requires a Git repository")
    return sorted(_status_path(line) for line in result.stdout.splitlines() if len(line) >= 4)


def publish_migration_commit(
    repository: Path,
    *,
    operation_id: str,
    changed: list[str],
    cancel_requested: Cancel = None,
) -> MigrationCommit:
    branch = f"chore/uv-fleet/adopt-uv-{operation_id.split('-')[-1][:8]}"
    output: list[str] = []
    commands = (
        ("git", "switch", "-c", branch),
        ("git", "add", *changed),
        ("git", "diff", "--cached", "--check"),
        ("git", "commit", "-m", "chore: adopt uv"),
    )
    try:
        for argv in commands:
            result = run_command(
                *argv, cwd=repository, timeout=120.0, cancel_requested=cancel_requested
            )
            output.append(result.stdout or result.stderr)
            if result.returncode != 0:
                return MigrationCommit(branch=branch, commit=None, output=tuple(output))
        head = run_command(
            "git", "rev-parse", "HEAD", cwd=repository, timeout=30.0,
            cancel_requested=cancel_requested,
        )
    except CommandCancelledError as exc:
        raise OperationCancelledError(str(exc)) from exc
    commit = head.stdout.strip() if head.returncode == 0 else None
    return MigrationCommit(branch=branch, commit=commit, output=tuple(output))


def _status_path(line: str) -> str:
    value = line[3:].strip()
    if " -> " in value:
        value = value.split(" -> ", 1)[1]
    return value.strip('"')
