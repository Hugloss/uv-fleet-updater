from __future__ import annotations

from uv_fleet.core.errors import TargetSelectionError
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.core.models.target import DependencyGroupTarget, DependencyTarget, OperationTarget
from uv_fleet.core.vocabulary import FleetScope
from uv_fleet.runtime.state import LocalStateReadView
from uv_fleet.services.campaigns import dependency_group_packages
from uv_fleet.services.dependencies import dependency_usage
from uv_fleet.services.repositories import RepositoryService


class DependencyTargetSelection:
    def __init__(self, repositories: RepositoryService) -> None:
        self._repositories = repositories

    def dependency(self, state: LocalStateReadView, target: OperationTarget | None) -> list[RepositoryCatalogEntry]:
        if not isinstance(target, DependencyTarget):
            raise TargetSelectionError("Dependency target selector requires a dependency target")
        selected = [entry for entry in self._included(state) if dependency_usage(entry.repository.path, target) is not None]
        if not selected:
            raise TargetSelectionError(f"No included repositories use dependency {target.package}")
        return selected

    def group(self, state: LocalStateReadView, target: OperationTarget | None) -> list[RepositoryCatalogEntry]:
        if not isinstance(target, DependencyGroupTarget):
            raise TargetSelectionError("Dependency-group selector requires a dependency-group target")
        selected = [
            entry for entry in self._included(state)
            if dependency_group_packages(entry.repository.path, target.group) is not None
        ]
        if not selected:
            raise TargetSelectionError(f"No included repositories declare dependency group {target.group}")
        return selected

    def _included(self, state: LocalStateReadView) -> list[RepositoryCatalogEntry]:
        return [entry for entry in self._repositories.list(state) if entry.scope is FleetScope.INCLUDED]
