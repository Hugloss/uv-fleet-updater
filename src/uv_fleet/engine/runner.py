from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from uv_fleet.core.identity import new_operation_id
from uv_fleet.core.models.operation import OperationExecution
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import DependencyTarget
from uv_fleet.core.vocabulary import OperationAction
from uv_fleet.engine.context import OperationContext
from uv_fleet.engine.operations import init, plan, review, update, verify

DEFAULT_OPERATION_TIMEOUT_SECONDS = 3600.0


class EngineRunner:
    """Native typed implementation for core repository operations."""

    def __init__(self, timeout_seconds: float = DEFAULT_OPERATION_TIMEOUT_SECONDS) -> None:
        self._timeout_seconds = timeout_seconds

    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None = None,
        operation_id: str | None = None,
        target: DependencyTarget | None = None,
        cancel_requested: Callable[[], bool] | None = None,
    ) -> OperationExecution:
        resolved = repository.expanduser().resolve()
        context = OperationContext(
            repository=resolved,
            identity=RepositoryIdentity(name=resolved.name, path=resolved),
            action=action,
            operation_id=operation_id or new_operation_id(),
            fleet_run_id=fleet_run_id,
            target=target,
            timeout_seconds=self._timeout_seconds,
            cancel_requested=cancel_requested,
        )
        match action:
            case OperationAction.INIT | OperationAction.STATUS | OperationAction.GIT_READY | OperationAction.GIT_PREPARE:
                return init.run(context)
            case OperationAction.PLAN:
                return plan.run(context)
            case OperationAction.UPDATE:
                return update.run(context)
            case OperationAction.VERIFY:
                return verify.run(context)
            case OperationAction.PREPARE_REVIEW:
                return review.run(context)
        raise ValueError(f"Native engine does not implement action: {action.value}")
