from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from uv_fleet.core.capabilities import CapabilityRunnerKind, capability_for
from uv_fleet.core.models.enums import OperationAction
from uv_fleet.core.models.operation import OperationExecution
from uv_fleet.core.models.target import DependencyTarget, MigrationTarget, OperationTarget, UvRecipeTarget
from uv_fleet.integrations.campaigns import CampaignRunner
from uv_fleet.integrations.engine import EngineRunner
from uv_fleet.integrations.migration import MigrationRunner
from uv_fleet.integrations.recipes import UvRecipeRunner


class ProductOperationRunner:
    """Resolve typed operation intent through the capability registry, then invoke one adapter."""

    def __init__(self) -> None:
        self._engine = EngineRunner()
        self._recipes = UvRecipeRunner()
        self._migration = MigrationRunner()
        self._campaigns = CampaignRunner()
        self._runners: dict[CapabilityRunnerKind, Callable[..., OperationExecution]] = {
            CapabilityRunnerKind.ENGINE: self._run_engine,
            CapabilityRunnerKind.RECIPE: self._run_recipe,
            CapabilityRunnerKind.MIGRATION: self._run_migration,
            CapabilityRunnerKind.CAMPAIGN: self._campaigns.run,
        }

    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None = None,
        target: OperationTarget | None = None,
        cancel_requested: Callable[[], bool] | None = None,
    ) -> OperationExecution:
        capability = capability_for(action, target)
        return self._runners[capability.runner_kind](
            repository,
            action,
            fleet_run_id=fleet_run_id,
            target=target,
            cancel_requested=cancel_requested,
        )

    def _run_engine(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None,
        target: OperationTarget | None,
        cancel_requested: Callable[[], bool] | None,
    ) -> OperationExecution:
        if target is not None and not isinstance(target, DependencyTarget):
            raise RuntimeError("Capability registry assigned a non-dependency target to the engine adapter")
        return self._engine.run(
            repository,
            action,
            fleet_run_id=fleet_run_id,
            target=target,
            cancel_requested=cancel_requested,
        )

    def _run_recipe(
        self,
        repository: Path,
        _action: OperationAction,
        *,
        fleet_run_id: str | None,
        target: OperationTarget | None,
        cancel_requested: Callable[[], bool] | None,
    ) -> OperationExecution:
        if not isinstance(target, UvRecipeTarget):
            raise RuntimeError("Capability registry assigned an invalid target to the recipe adapter")
        return self._recipes.run(
            repository,
            target,
            fleet_run_id=fleet_run_id,
            cancel_requested=cancel_requested,
        )

    def _run_migration(
        self,
        repository: Path,
        _action: OperationAction,
        *,
        fleet_run_id: str | None,
        target: OperationTarget | None,
        cancel_requested: Callable[[], bool] | None,
    ) -> OperationExecution:
        if not isinstance(target, MigrationTarget):
            raise RuntimeError("Capability registry assigned an invalid target to the migration adapter")
        return self._migration.run(
            repository,
            target,
            fleet_run_id=fleet_run_id,
            cancel_requested=cancel_requested,
        )
