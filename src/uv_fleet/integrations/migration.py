from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import shutil

from uv_fleet.core.identity import new_operation_id
from uv_fleet.core.models.enums import ExecutionStatus, FleetScope, MigrationReadiness, MigrationSource, OperationAction, Verdict
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.migration import MigrationResult
from uv_fleet.core.models.operation import OperationExecution, OperationReport
from uv_fleet.core.models.provenance import OperationProvenance
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import MigrationTarget
from uv_fleet.core.ports.operation_runner import OperationCancelledError
from uv_fleet.core.time import utc_now
from uv_fleet.integrations.commands import CommandCancelledError, run_command
from uv_fleet.core.migration_detection import detect_migration_candidate


class MigrationRunner:
    """Apply only migration shapes classified SAFE_AUTOMATIC by the canonical detector."""

    def run(
        self,
        repository: Path,
        target: MigrationTarget,
        *,
        fleet_run_id: str | None = None,
        cancel_requested: Callable[[], bool] | None = None,
    ) -> OperationExecution:
        repository = repository.expanduser().resolve()
        identity = RepositoryIdentity(name=repository.name, path=repository)
        candidate = detect_migration_candidate(repository)
        if candidate.readiness is not MigrationReadiness.SAFE_AUTOMATIC:
            raise ValueError(f"Repository is not safe for automatic Adopt UV migration: {candidate.readiness.value}")
        before = _changed_files(repository, cancel_requested)
        if before:
            raise ValueError("Adopt UV requires a clean Git worktree")
        operation_id = new_operation_id()
        started_at = utc_now()
        argv_steps = _steps(candidate.source, repository)
        venv = repository / ".venv"
        venv_existed = venv.exists()
        outputs: list[str] = []
        try:
            for argv in argv_steps:
                result = run_command(*argv, cwd=repository, timeout=3600.0, cancel_requested=cancel_requested)
                outputs.append(result.stdout or result.stderr)
                if result.returncode != 0:
                    return self._report(identity, target, candidate.source, operation_id, fleet_run_id, started_at, Verdict.FAILED, ReasonCode.OPERATION_FAILED, outputs, [], None, None)
        except CommandCancelledError as exc:
            raise OperationCancelledError(str(exc)) from exc
        finally:
            if not venv_existed and venv.exists():
                shutil.rmtree(venv, ignore_errors=True)
        changed = _changed_files(repository, cancel_requested)
        allowed = {"uv.lock"} if candidate.source is MigrationSource.PYPROJECT else {"pyproject.toml", "uv.lock"}
        unexpected = [item for item in changed if item not in allowed]
        if unexpected or not changed:
            return self._report(
                identity, target, candidate.source, operation_id, fleet_run_id, started_at, Verdict.FAILED,
                ReasonCode.UNEXPECTED_FILE_CHANGES if unexpected else ReasonCode.OPERATION_FAILED, outputs, changed, None, None
            )
        branch = f"chore/uv-fleet/adopt-uv-{operation_id.split('-')[-1][:8]}"
        try:
            for argv in (["git", "switch", "-c", branch], ["git", "add", *changed], ["git", "diff", "--cached", "--check"], ["git", "commit", "-m", "chore: adopt uv"]):
                result = run_command(*argv, cwd=repository, timeout=120.0, cancel_requested=cancel_requested)
                outputs.append(result.stdout or result.stderr)
                if result.returncode != 0:
                    return self._report(identity, target, candidate.source, operation_id, fleet_run_id, started_at, Verdict.FAILED, ReasonCode.OPERATION_FAILED, outputs, changed, branch, None)
            commit_result = run_command("git", "rev-parse", "HEAD", cwd=repository, timeout=30.0, cancel_requested=cancel_requested)
            commit = commit_result.stdout.strip() if commit_result.returncode == 0 else None
        except CommandCancelledError as exc:
            raise OperationCancelledError(str(exc)) from exc
        return self._report(
            identity,
            target,
            candidate.source,
            operation_id,
            fleet_run_id,
            started_at,
            Verdict.UPDATED,
            ReasonCode.MIGRATION_APPLIED,
            outputs,
            changed,
            branch,
            commit,
        )

    @staticmethod
    def _report(
        identity: RepositoryIdentity,
        target: MigrationTarget,
        source: MigrationSource,
        operation_id: str,
        fleet_run_id: str | None,
        started_at,
        verdict: Verdict,
        reason: ReasonCode,
        outputs: list[str],
        changed: list[str],
        branch: str | None,
        commit: str | None,
    ) -> OperationExecution:
        report = OperationReport(
            action=OperationAction.ADOPT_UV,
            target=target,
            provenance=OperationProvenance(
                operation_id=operation_id,
                fleet_run_id=fleet_run_id,
                started_at=started_at,
                finished_at=utc_now(),
                repository_id=identity.repository_id,
                before=None,
                after=None,
            ),
            repository=identity,
            execution_status=ExecutionStatus.COMPLETED if verdict.successful else ExecutionStatus.FAILED,
            repository_verdict=verdict,
            reason_code=reason,
            scope=FleetScope.INCLUDED,
            migration=MigrationResult(
                source=source,
                readiness=MigrationReadiness.SAFE_AUTOMATIC,
                created_files=[name for name in changed if name in {"pyproject.toml", "uv.lock"}],
                changed_files=changed,
                validation_steps=["uv lock --check", "uv sync --locked", "git diff --cached --check"],
                branch=branch,
                commit=commit,
            ),
        )
        output = "\n".join(part for part in outputs if part)
        return OperationExecution(returncode=0 if verdict.successful else 1, stdout=output, stderr="", report=report)


def _steps(source: MigrationSource, repository: Path) -> list[list[str]]:
    if source is MigrationSource.PYPROJECT:
        return [["uv", "lock"], ["uv", "lock", "--check"], ["uv", "sync", "--locked"]]
    if source is MigrationSource.PIP_TOOLS:
        steps = [["uv", "init", "--bare", "--no-workspace", "--no-pin-python", "--author-from", "none"]]
        add = ["uv", "add", "-r", "requirements.in"]
        if (repository / "requirements.txt").exists():
            add += ["-c", "requirements.txt"]
        steps += [add, ["uv", "lock", "--check"], ["uv", "sync", "--locked"]]
        return steps
    raise ValueError(f"Unsupported automatic migration source: {source.value}")


def _changed_files(repository: Path, cancel_requested: Callable[[], bool] | None) -> list[str]:
    try:
        result = run_command("git", "status", "--porcelain", cwd=repository, timeout=30.0, cancel_requested=cancel_requested)
    except CommandCancelledError as exc:
        raise OperationCancelledError(str(exc)) from exc
    if result.returncode != 0:
        raise ValueError("Adopt UV requires a Git repository")
    return sorted(line[3:].strip() for line in result.stdout.splitlines() if len(line) >= 4)
