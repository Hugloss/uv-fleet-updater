from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from uv_fleet.core.errors import CapabilityUnavailable
from uv_fleet.core.models.operation import OperationExecution
from uv_fleet.core.models.target import DependencyGroupTarget, OperationTarget, PythonTarget
from uv_fleet.core.vocabulary import OperationAction
from uv_fleet.integrations.dependency_group_campaign import DependencyGroupCampaignRunner
from uv_fleet.integrations.python_campaign import PythonCampaignRunner
from uv_fleet.integrations.review_preparation import ReviewPreparationRunner


class CampaignRunner:
    """Thin typed dispatcher across focused campaign implementations."""

    def __init__(self) -> None:
        self._python = PythonCampaignRunner()
        self._group = DependencyGroupCampaignRunner()
        self._review = ReviewPreparationRunner()

    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None,
        operation_id: str | None = None,
        target: OperationTarget | None = None,
        cancel_requested: Callable[[], bool] | None = None,
    ) -> OperationExecution:
        if not isinstance(target, (PythonTarget, DependencyGroupTarget)):
            raise CapabilityUnavailable(
                "Campaign capability requires a Python or dependency-group target"
            )
        if action is OperationAction.PREPARE_REVIEW:
            return self._review.run(
                repository,
                target,
                fleet_run_id=fleet_run_id,
                operation_id=operation_id,
            )
        if action is not OperationAction.PLAN and action is not OperationAction.UPDATE:
            raise CapabilityUnavailable(f"Unsupported campaign action: {action.value}")
        if isinstance(target, PythonTarget):
            return self._python.run(
                repository,
                action,
                target,
                fleet_run_id=fleet_run_id,
                operation_id=operation_id,
                cancel_requested=cancel_requested,
            )
        return self._group.run(
            repository,
            action,
            target,
            fleet_run_id=fleet_run_id,
            operation_id=operation_id,
            cancel_requested=cancel_requested,
        )
