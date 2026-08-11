from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from uv_fleet.core.capability_model import CapabilityDefinition, CapabilityTargetSelector
from uv_fleet.core.errors import TargetSelectionError
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.vocabulary import FleetScope
from uv_fleet.runtime.state import LocalStateReadView
from uv_fleet.services.migration import MigrationService
from uv_fleet.services.repositories import RepositoryService
from uv_fleet.services.target_selection_dependency import DependencyTargetSelection
from uv_fleet.services.target_selection_projection import ProjectionTargetSelection
from uv_fleet.services.target_selection_python import PythonTargetSelection

Selector = Callable[[LocalStateReadView, OperationTarget | None], list[RepositoryCatalogEntry]]


@dataclass(slots=True)
class FleetTargetSelector:
    """Thin selector registry; capability-family eligibility lives in focused owners."""

    repositories: RepositoryService
    migration: MigrationService
    _selectors: dict[CapabilityTargetSelector, Selector] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        dependency = DependencyTargetSelection(self.repositories)
        python = PythonTargetSelection(self.repositories)
        projection = ProjectionTargetSelection(self.repositories, self.migration)
        self._selectors = {
            CapabilityTargetSelector.INCLUDED: self._included,
            CapabilityTargetSelector.DEPENDENCY_USAGE: dependency.dependency,
            CapabilityTargetSelector.DEPENDENCY_GROUP_USAGE: dependency.group,
            CapabilityTargetSelector.PYTHON_PROJECT: python.select,
            CapabilityTargetSelector.MIGRATION_SAFE: projection.migration_safe,
            CapabilityTargetSelector.REVIEW_READY: projection.review_ready,
        }

    def select(
        self,
        capability: CapabilityDefinition,
        state: LocalStateReadView,
        target: OperationTarget | None,
        repository_ids: set[str] | None,
    ) -> list[RepositoryCatalogEntry]:
        selected = self._selectors[capability.selector](state, target)
        selected = self._restrict_repository_ids(selected, repository_ids)
        if not selected:
            raise TargetSelectionError(f"No repositories are eligible for capability {capability.capability_id}")
        return selected

    def _included(self, state: LocalStateReadView, _target: OperationTarget | None) -> list[RepositoryCatalogEntry]:
        return [entry for entry in self.repositories.list(state) if entry.scope is FleetScope.INCLUDED]

    @staticmethod
    def _restrict_repository_ids(
        selected: list[RepositoryCatalogEntry],
        repository_ids: set[str] | None,
    ) -> list[RepositoryCatalogEntry]:
        if repository_ids is None:
            return selected
        eligible_by_id = {entry.repository.repository_id: entry for entry in selected}
        missing = repository_ids - set(eligible_by_id)
        if missing:
            raise TargetSelectionError(
                "Requested repositories are not eligible fleet targets: " + ", ".join(sorted(missing))
            )
        return [entry for entry in selected if entry.repository.repository_id in repository_ids]
