from __future__ import annotations

from dataclasses import dataclass

from uv_fleet.core.capability_registry import capability_for
from uv_fleet.core.models.fleet import FleetSnapshot
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.projections import build_fleet_snapshot
from uv_fleet.core.vocabulary import OperationAction
from uv_fleet.runtime.state import LocalState
from uv_fleet.services.capability_admission import FleetCapabilityAdmission
from uv_fleet.services.fleet_projection import repository_view
from uv_fleet.services.migration import MigrationService
from uv_fleet.services.repositories import RepositoryService
from uv_fleet.services.target_selection import FleetTargetSelector


@dataclass(frozen=True, slots=True)
class FleetTargetSelection:
    """Targets resolved from one durable fleet-state revision."""

    state_revision: int
    targets: tuple[RepositoryCatalogEntry, ...]



class FleetService:
    """Build fleet projections and delegate fleet admission to explicit capability policy owners."""

    def __init__(
        self,
        repositories: RepositoryService,
        state: LocalState,
        migration: MigrationService,
        admission: FleetCapabilityAdmission | None = None,
    ) -> None:
        self._repositories = repositories
        self._state = state
        self._admission = admission or FleetCapabilityAdmission(
            FleetTargetSelector(repositories, migration)
        )

    def snapshot(self) -> FleetSnapshot:
        state = self._state.read_view()
        repositories = [
            repository_view(entry, state.journal)
            for entry in self._repositories.list(state)
        ]
        return build_fleet_snapshot(
            repositories,
            state_revision=state.state_revision,
            journal_revision=state.journal.revision,
            active_fleet_run=state.journal.active_run_detail(),
            latest_fleet_runs=state.journal.latest_run_details(),
        )

    def target_selection(
        self,
        action: OperationAction,
        *,
        target: OperationTarget | None = None,
        repository_ids: set[str] | None = None,
    ) -> FleetTargetSelection:
        state = self._state.read_view()
        capability = capability_for(action, target)
        targets = self._admission.targets(capability, state, target, repository_ids)
        return FleetTargetSelection(state_revision=state.state_revision, targets=tuple(targets))
