from __future__ import annotations

from uv_fleet.core.errors import TargetSelectionError
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.core.models.target import OperationTarget, PythonTarget
from uv_fleet.core.vocabulary import FleetScope, PythonCampaignMode
from uv_fleet.runtime.state import LocalStateReadView
from uv_fleet.services.campaigns import is_simple_requires_python, python_configuration
from uv_fleet.services.repositories import RepositoryService


class PythonTargetSelection:
    def __init__(self, repositories: RepositoryService) -> None:
        self._repositories = repositories

    def select(self, state: LocalStateReadView, target: OperationTarget | None) -> list[RepositoryCatalogEntry]:
        if not isinstance(target, PythonTarget):
            raise TargetSelectionError("Python selector requires a Python target")
        selected = [entry for entry in self._repositories.list(state) if entry.scope is FleetScope.INCLUDED]
        if target.mode is PythonCampaignMode.MINIMUM_SUPPORTED:
            selected = [
                entry for entry in selected
                if is_simple_requires_python(python_configuration(entry.repository.path)[0])
            ]
            if not selected:
                raise TargetSelectionError("No repositories have an automatically updatable requires-python lower bound")
        return selected
