from __future__ import annotations

from uv_fleet.core.models.command_center import FleetCommandCenter, RecipeFleetStatus
from uv_fleet.core.capability_registry import recipe_capability_definitions
from uv_fleet.core.vocabulary import FleetScope, OperationAction, ResultFreshness
from uv_fleet.core.models.target import UvRecipeTarget
from uv_fleet.core.recipes import recipe_spec
from uv_fleet.core.models.run import fleet_run_outcome
from uv_fleet.runtime.state import LocalState
from uv_fleet.services.repositories import RepositoryService


class CommandCenterService:
    """Project the supported UV command surface over one pinned durable state cut."""

    def __init__(self, repositories: RepositoryService, state: LocalState) -> None:
        self._repositories = repositories
        self._state = state

    def status(self) -> FleetCommandCenter:
        state = self._state.read_view()
        included = [entry for entry in self._repositories.list(state) if entry.scope is FleetScope.INCLUDED]
        rows: list[RecipeFleetStatus] = []
        for capability in recipe_capability_definitions(configurable=False):
            recipe = capability.recipe
            assert recipe is not None
            spec = recipe_spec(recipe)
            target = UvRecipeTarget(recipe=recipe)
            successful = attention = stale = not_run = 0
            attention_ids: list[str] = []
            stale_ids: list[str] = []
            for entry in included:
                current = state.journal.current(entry.repository.path, OperationAction.RECIPE, target)
                if current is None:
                    not_run += 1
                elif current.freshness is ResultFreshness.STALE:
                    stale += 1
                    stale_ids.append(entry.repository.repository_id)
                elif current.report.repository_verdict.needs_attention:
                    attention += 1
                    attention_ids.append(entry.repository.repository_id)
                else:
                    successful += 1
            latest = state.journal.latest_run_detail(OperationAction.RECIPE, target)
            rows.append(
                RecipeFleetStatus(
                    spec=spec,
                    repositories=len(included),
                    successful=successful,
                    needs_attention=attention,
                    stale=stale,
                    not_run=not_run,
                    attention_repository_ids=sorted(attention_ids),
                    stale_repository_ids=sorted(stale_ids),
                    latest_run_id=latest.run.fleet_run_id if latest else None,
                    latest_outcome=fleet_run_outcome(latest.run) if latest else None,
                )
            )
        return FleetCommandCenter(
            durable_revision=state.durable_revision,
            journal_revision=state.journal.revision,
            recipes=rows,
        )
