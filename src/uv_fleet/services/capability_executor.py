from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from uv_fleet.core.capabilities import CapabilityRunnerKind, capability_for
from uv_fleet.core.models.operation import OperationExecution
from uv_fleet.core.models.target import (
    DependencyTarget,
    MigrationTarget,
    OperationTarget,
    UvRecipeTarget,
)
from uv_fleet.core.vocabulary import OperationAction
from uv_fleet.engine.runner import EngineRunner
from uv_fleet.integrations.campaigns import CampaignRunner
from uv_fleet.integrations.migration import MigrationRunner
from uv_fleet.integrations.recipes import UvRecipeRunner
from uv_fleet.runtime.execution import ExecutionCoordinator, ExecutionSession
from uv_fleet.runtime.journal import Journal

Adapter = Callable[
    [Path, OperationAction, str | None, OperationTarget | None, Callable[[], bool] | None],
    OperationExecution,
]


@dataclass(frozen=True, slots=True)
class CapabilityAdapters:
    engine: Adapter
    recipe: Adapter
    migration: Adapter
    campaign: Adapter

    @classmethod
    def defaults(cls) -> "CapabilityAdapters":
        engine = EngineRunner()
        recipes = UvRecipeRunner()
        migration = MigrationRunner()
        campaigns = CampaignRunner()

        def run_engine(repository, action, fleet_run_id, target, cancel_requested):
            if target is not None and not isinstance(target, DependencyTarget):
                raise RuntimeError("Engine capability requires a dependency target or no target")
            return engine.run(
                repository,
                action,
                fleet_run_id=fleet_run_id,
                target=target,
                cancel_requested=cancel_requested,
            )

        def run_recipe(repository, action, fleet_run_id, target, cancel_requested):
            del action
            if not isinstance(target, UvRecipeTarget):
                raise RuntimeError("Recipe capability requires a recipe target")
            return recipes.run(
                repository,
                target,
                fleet_run_id=fleet_run_id,
                cancel_requested=cancel_requested,
            )

        def run_migration(repository, action, fleet_run_id, target, cancel_requested):
            del action
            if not isinstance(target, MigrationTarget):
                raise RuntimeError("Migration capability requires a migration target")
            return migration.run(
                repository,
                target,
                fleet_run_id=fleet_run_id,
                cancel_requested=cancel_requested,
            )

        def run_campaign(repository, action, fleet_run_id, target, cancel_requested):
            return campaigns.run(
                repository,
                action,
                fleet_run_id=fleet_run_id,
                target=target,
                cancel_requested=cancel_requested,
            )

        return cls(run_engine, run_recipe, run_migration, run_campaign)

    @classmethod
    def uniform(cls, runner: object) -> "CapabilityAdapters":
        """Test seam: route every capability kind through one typed fake runner."""

        def run(repository, action, fleet_run_id, target, cancel_requested):
            kwargs: dict[str, object] = {
                "fleet_run_id": fleet_run_id,
                "cancel_requested": cancel_requested,
            }
            if target is not None:
                kwargs["target"] = target
            return runner.run(repository, action, **kwargs)  # type: ignore[attr-defined,no-any-return]

        return cls(run, run, run, run)


class CapabilityExecutor:
    """Perform one resolved capability and atomically commit its canonical result."""

    def __init__(
        self,
        journal: Journal,
        execution: ExecutionCoordinator,
        adapters: CapabilityAdapters | None = None,
    ) -> None:
        self._journal = journal
        self._execution = execution
        resolved = adapters or CapabilityAdapters.defaults()
        self._adapters: dict[CapabilityRunnerKind, Adapter] = {
            CapabilityRunnerKind.ENGINE: resolved.engine,
            CapabilityRunnerKind.RECIPE: resolved.recipe,
            CapabilityRunnerKind.MIGRATION: resolved.migration,
            CapabilityRunnerKind.CAMPAIGN: resolved.campaign,
        }

    def run_direct(
        self,
        repository: Path,
        action: OperationAction,
        *,
        target: OperationTarget | None = None,
    ) -> OperationExecution:
        ticket = self._execution.reserve_direct()
        with self._execution.activate(ticket) as session:
            return self._run_and_commit(
                repository,
                action,
                target=target,
                session=session,
                fleet_run_id=None,
                cancel_requested=session.cancel_requested,
            )

    def run_fleet(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str,
        target: OperationTarget | None,
        session: ExecutionSession,
        cancel_requested: Callable[[], bool],
    ) -> OperationExecution:
        session.assert_fleet_owner(fleet_run_id)
        return self._run_and_commit(
            repository,
            action,
            target=target,
            session=session,
            fleet_run_id=fleet_run_id,
            cancel_requested=cancel_requested,
        )

    def _run_and_commit(
        self,
        repository: Path,
        action: OperationAction,
        *,
        target: OperationTarget | None,
        session: ExecutionSession,
        fleet_run_id: str | None,
        cancel_requested: Callable[[], bool] | None,
    ) -> OperationExecution:
        capability = capability_for(action, target)
        adapter = self._adapters[capability.runner_kind]
        result = adapter(repository, action, fleet_run_id, target, cancel_requested)
        session.assert_owner()
        self._journal.commit_operation(result.report)
        return result
