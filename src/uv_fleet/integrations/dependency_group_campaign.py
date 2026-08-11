from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from uv_fleet.core.identity import new_operation_id
from uv_fleet.core.models.operation import OperationExecution, ValidationResult
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import DependencyGroupTarget
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import OperationAction
from uv_fleet.engine.command import CommandCancelledError, run_command
from uv_fleet.engine.errors import OperationCancelledError
from uv_fleet.integrations.campaign_reporting import build_campaign_execution
from uv_fleet.integrations.campaign_validation import validate_campaign


class DependencyGroupCampaignRunner:
    """Execute dependency-group PLAN/UPDATE semantics only."""

    def run(
        self,
        repository: Path,
        action: OperationAction,
        target: DependencyGroupTarget,
        *,
        fleet_run_id: str | None,
        operation_id: str | None = None,
        cancel_requested: Callable[[], bool] | None,
    ) -> OperationExecution:
        identity = RepositoryIdentity(name=repository.name, path=repository)
        operation_id = operation_id or new_operation_id()
        started_at = utc_now()
        lock_path = repository / "uv.lock"
        before = lock_path.read_bytes() if lock_path.is_file() else None
        argv = ["uv", "lock", "--upgrade-group", target.group]
        if action is OperationAction.PLAN:
            argv.append("--dry-run")
        try:
            result = run_command(
                *argv, cwd=repository, timeout=3600, cancel_requested=cancel_requested
            )
        except CommandCancelledError as exc:
            raise OperationCancelledError(str(exc)) from exc
        after = lock_path.read_bytes() if lock_path.is_file() else None
        validation = (
            validate_campaign(repository, target, cancel_requested)
            if result.returncode == 0 and action is OperationAction.UPDATE
            else ValidationResult()
        )
        return build_campaign_execution(
            identity=identity,
            operation_id=operation_id,
            fleet_run_id=fleet_run_id,
            started_at=started_at,
            action=action,
            target=target,
            result=result,
            changed=before != after,
            validation=validation,
        )
