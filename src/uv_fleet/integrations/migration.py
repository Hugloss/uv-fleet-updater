from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from uv_fleet.core.errors import MigrationPreconditionFailed
from uv_fleet.core.identity import new_operation_id
from uv_fleet.core.migration_detection import detect_migration_candidate
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationExecution
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import MigrationTarget
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import MigrationReadiness, MigrationSource, Verdict
from uv_fleet.integrations.migration_execution import execute_migration_plan
from uv_fleet.integrations.migration_git import changed_files, publish_migration_commit
from uv_fleet.integrations.migration_plan import automatic_migration_plan
from uv_fleet.integrations.migration_reporting import build_migration_execution


class MigrationRunner:
    """Coordinate one safe automatic Adopt UV migration from canonical plan to local review commit."""

    def run(
        self,
        repository: Path,
        target: MigrationTarget,
        *,
        fleet_run_id: str | None = None,
        operation_id: str | None = None,
        cancel_requested: Callable[[], bool] | None = None,
    ) -> OperationExecution:
        repository = repository.expanduser().resolve()
        identity = RepositoryIdentity(name=repository.name, path=repository)
        candidate = detect_migration_candidate(repository)
        if candidate.readiness is not MigrationReadiness.SAFE_AUTOMATIC:
            raise MigrationPreconditionFailed(
                f"Repository is not safe for automatic Adopt UV migration: {candidate.readiness.value}"
            )
        if changed_files(repository, cancel_requested):
            raise MigrationPreconditionFailed("Adopt UV requires a clean Git worktree")

        plan = automatic_migration_plan(
            candidate.source,
            has_compiled_requirements=(repository / "requirements.txt").exists(),
        )
        operation_id = operation_id or new_operation_id()
        started_at = utc_now()
        steps = execute_migration_plan(repository, plan, cancel_requested)
        outputs = list(steps.output)
        if not steps.succeeded:
            return self._failed(
                identity, target, candidate.source, operation_id, fleet_run_id,
                started_at, outputs, [], plan.validation_steps, ReasonCode.OPERATION_FAILED,
            )

        changed = changed_files(repository, cancel_requested)
        unexpected = sorted(set(changed) - plan.allowed_changed_files)
        if unexpected or not changed:
            reason = ReasonCode.UNEXPECTED_FILE_CHANGES if unexpected else ReasonCode.OPERATION_FAILED
            return self._failed(
                identity, target, candidate.source, operation_id, fleet_run_id,
                started_at, outputs, changed, plan.validation_steps, reason,
            )

        published = publish_migration_commit(
            repository,
            operation_id=operation_id,
            changed=changed,
            cancel_requested=cancel_requested,
        )
        outputs.extend(published.output)
        if published.commit is None:
            return self._failed(
                identity, target, candidate.source, operation_id, fleet_run_id,
                started_at, outputs, changed, plan.validation_steps, ReasonCode.OPERATION_FAILED,
                branch=published.branch,
            )
        return build_migration_execution(
            identity=identity,
            target=target,
            source=candidate.source,
            operation_id=operation_id,
            fleet_run_id=fleet_run_id,
            started_at=started_at,
            verdict=Verdict.UPDATED,
            reason=ReasonCode.MIGRATION_APPLIED,
            outputs=outputs,
            changed=changed,
            validation_steps=plan.validation_steps,
            branch=published.branch,
            commit=published.commit,
        )

    @staticmethod
    def _failed(
        identity: RepositoryIdentity,
        target: MigrationTarget,
        source: MigrationSource,
        operation_id: str,
        fleet_run_id: str | None,
        started_at: datetime,
        outputs: list[str],
        changed: list[str],
        validation_steps: tuple[str, ...],
        reason: ReasonCode,
        *,
        branch: str | None = None,
    ) -> OperationExecution:
        return build_migration_execution(
            identity=identity,
            target=target,
            source=source,
            operation_id=operation_id,
            fleet_run_id=fleet_run_id,
            started_at=started_at,
            verdict=Verdict.FAILED,
            reason=reason,
            outputs=outputs,
            changed=changed,
            validation_steps=validation_steps,
            branch=branch,
        )
