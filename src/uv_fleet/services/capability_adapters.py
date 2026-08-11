from __future__ import annotations

from dataclasses import dataclass

from uv_fleet.core.capability_model import CapabilityDefinition, CapabilityRunnerKind
from uv_fleet.core.errors import CapabilityUnavailable
from uv_fleet.core.models.operation import OperationExecution
from uv_fleet.core.models.target import DependencyTarget, MigrationTarget, UvRecipeTarget
from uv_fleet.core.ports.capability_adapter import CapabilityAdapter, CapabilityExecutionRequest
from uv_fleet.engine.runner import EngineRunner
from uv_fleet.integrations.campaigns import CampaignRunner
from uv_fleet.integrations.migration import MigrationRunner
from uv_fleet.integrations.recipes import UvRecipeRunner


@dataclass(slots=True)
class EngineCapabilityAdapter:
    runner: EngineRunner

    def execute(self, request: CapabilityExecutionRequest) -> OperationExecution:
        target = request.target
        if target is not None and not isinstance(target, DependencyTarget):
            raise CapabilityUnavailable("Engine capability requires a dependency target or no target")
        return self.runner.run(
            request.repository,
            request.action,
            fleet_run_id=request.fleet_run_id,
            operation_id=request.operation_id,
            target=target,
            cancel_requested=request.cancel_requested,
        )


@dataclass(slots=True)
class RecipeCapabilityAdapter:
    runner: UvRecipeRunner

    def execute(self, request: CapabilityExecutionRequest) -> OperationExecution:
        if not isinstance(request.target, UvRecipeTarget):
            raise CapabilityUnavailable("Recipe capability requires a recipe target")
        return self.runner.run(
            request.repository,
            request.target,
            fleet_run_id=request.fleet_run_id,
            operation_id=request.operation_id,
            cancel_requested=request.cancel_requested,
        )


@dataclass(slots=True)
class MigrationCapabilityAdapter:
    runner: MigrationRunner

    def execute(self, request: CapabilityExecutionRequest) -> OperationExecution:
        if not isinstance(request.target, MigrationTarget):
            raise CapabilityUnavailable("Migration capability requires a migration target")
        return self.runner.run(
            request.repository,
            request.target,
            fleet_run_id=request.fleet_run_id,
            operation_id=request.operation_id,
            cancel_requested=request.cancel_requested,
        )


@dataclass(slots=True)
class CampaignCapabilityAdapter:
    runner: CampaignRunner

    def execute(self, request: CapabilityExecutionRequest) -> OperationExecution:
        return self.runner.run(
            request.repository,
            request.action,
            fleet_run_id=request.fleet_run_id,
            operation_id=request.operation_id,
            target=request.target,
            cancel_requested=request.cancel_requested,
        )


class DefaultCapabilityAdapterRegistry:
    """Own runner-family bindings; CapabilityExecutor sees only the resolver contract."""

    def __init__(self) -> None:
        self._adapters: dict[CapabilityRunnerKind, CapabilityAdapter] = {
            CapabilityRunnerKind.ENGINE: EngineCapabilityAdapter(EngineRunner()),
            CapabilityRunnerKind.RECIPE: RecipeCapabilityAdapter(UvRecipeRunner()),
            CapabilityRunnerKind.MIGRATION: MigrationCapabilityAdapter(MigrationRunner()),
            CapabilityRunnerKind.CAMPAIGN: CampaignCapabilityAdapter(CampaignRunner()),
        }

    def resolve(self, capability: CapabilityDefinition) -> CapabilityAdapter:
        adapter = self._adapters.get(capability.runner_kind)
        if adapter is None:
            raise CapabilityUnavailable(
                f"No execution adapter is registered for capability {capability.capability_id}"
            )
        return adapter
