from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from uv_fleet.core.capability_model import CapabilityDefinition, CapabilityTargetSelector
from uv_fleet.core.errors import TargetSelectionError
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.core.models.target import DependencyGroupTarget, DependencyTarget, OperationTarget, PythonTarget
from uv_fleet.core.projections import FleetProjectionContext, build_review_preparation
from uv_fleet.core.vocabulary import FleetScope, PythonCampaignMode
from uv_fleet.runtime.state import LocalStateReadView
from uv_fleet.services.campaigns import dependency_group_packages, is_simple_requires_python, python_configuration
from uv_fleet.services.dependencies import dependency_usage
from uv_fleet.services.fleet_projection import repository_view
from uv_fleet.services.migration import MigrationService
from uv_fleet.services.repositories import RepositoryService

Selector = Callable[[LocalStateReadView, OperationTarget | None], list[RepositoryCatalogEntry]]


@dataclass(slots=True)
class FleetTargetSelector:
    repositories: RepositoryService
    migration: MigrationService

    def select(
        self,
        capability: CapabilityDefinition,
        state: LocalStateReadView,
        target: OperationTarget | None,
        repository_ids: set[str] | None,
    ) -> list[RepositoryCatalogEntry]:
        selector = self._selectors()[capability.selector]
        selected = selector(state, target)
        selected = self._restrict_repository_ids(selected, repository_ids)
        if not selected:
            raise TargetSelectionError(f"No repositories are eligible for capability {capability.capability_id}")
        return selected

    def _selectors(self) -> dict[CapabilityTargetSelector, Selector]:
        return {
            CapabilityTargetSelector.INCLUDED: self._included,
            CapabilityTargetSelector.DEPENDENCY_USAGE: self._dependency_usage,
            CapabilityTargetSelector.MIGRATION_SAFE: self._migration_safe,
            CapabilityTargetSelector.REVIEW_READY: self._review_ready,
            CapabilityTargetSelector.DEPENDENCY_GROUP_USAGE: self._dependency_group_usage,
            CapabilityTargetSelector.PYTHON_PROJECT: self._python_project,
        }

    def _included(self, state: LocalStateReadView, _target: OperationTarget | None) -> list[RepositoryCatalogEntry]:
        return [entry for entry in self.repositories.list(state) if entry.scope is FleetScope.INCLUDED]

    def _dependency_usage(
        self,
        state: LocalStateReadView,
        target: OperationTarget | None,
    ) -> list[RepositoryCatalogEntry]:
        if not isinstance(target, DependencyTarget):
            raise TargetSelectionError("Dependency target selector requires a dependency target")
        selected = [
            entry
            for entry in self._included(state, target)
            if dependency_usage(entry.repository.path, target) is not None
        ]
        if not selected:
            raise TargetSelectionError(f"No included repositories use dependency {target.package}")
        return selected

    def _dependency_group_usage(
        self,
        state: LocalStateReadView,
        target: OperationTarget | None,
    ) -> list[RepositoryCatalogEntry]:
        if not isinstance(target, DependencyGroupTarget):
            raise TargetSelectionError("Dependency-group selector requires a dependency-group target")
        selected = [
            entry
            for entry in self._included(state, target)
            if dependency_group_packages(entry.repository.path, target.group) is not None
        ]
        if not selected:
            raise TargetSelectionError(
                f"No included repositories declare dependency group {target.group}"
            )
        return selected

    def _python_project(
        self,
        state: LocalStateReadView,
        target: OperationTarget | None,
    ) -> list[RepositoryCatalogEntry]:
        if not isinstance(target, PythonTarget):
            raise TargetSelectionError("Python selector requires a Python target")
        selected = self._included(state, target)
        if target.mode is PythonCampaignMode.MINIMUM_SUPPORTED:
            selected = [
                entry
                for entry in selected
                if is_simple_requires_python(python_configuration(entry.repository.path)[0])
            ]
            if not selected:
                raise TargetSelectionError(
                    "No repositories have an automatically updatable requires-python lower bound"
                )
        return selected

    def _migration_safe(
        self,
        state: LocalStateReadView,
        _target: OperationTarget | None,
    ) -> list[RepositoryCatalogEntry]:
        return self.migration.safe_targets(state, None)

    def _review_ready(
        self,
        state: LocalStateReadView,
        target: OperationTarget | None,
    ) -> list[RepositoryCatalogEntry]:
        catalog = self.repositories.list(state)
        projection = FleetProjectionContext.build(
            [repository_view(entry, state.journal) for entry in catalog],
            state.journal.active_run_detail(),
            state.journal.latest_run_details(),
        )
        review = build_review_preparation(projection)
        if review is None or review.target != target:
            raise TargetSelectionError("No repositories have verified dependency changes ready for review")
        reviewable_ids = {repository.repository_id for repository in review.repositories}
        selected = [
            entry
            for entry in catalog
            if entry.scope is FleetScope.INCLUDED and entry.repository.repository_id in reviewable_ids
        ]
        if not selected:
            raise TargetSelectionError("No repositories have verified dependency changes ready for review")
        return selected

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
