from __future__ import annotations

from pathlib import Path

from uv_fleet.core.errors import RepositoryNotManaged
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.runtime.state import LocalState, LocalStateReadView
from uv_fleet.services.discovery import DiscoveryService


class RepositoryService:
    def __init__(self, state: LocalState, discovery: DiscoveryService) -> None:
        self._state = state
        self._discovery = discovery

    def list(self, view: LocalStateReadView | None = None) -> list[RepositoryCatalogEntry]:
        captured = view or self._state.read_view()
        return self._discovery.discover(captured.locations, captured.exclusions)

    def require_managed(self, raw_path: str) -> Path:
        requested = Path(raw_path).expanduser().resolve()
        managed = {entry.repository.path.resolve() for entry in self.list()}
        if requested not in managed:
            raise RepositoryNotManaged("Repository is not inside a configured UV Fleet location")
        return requested

    def exclude(self, raw_path: str, reason: str) -> RepositoryCatalogEntry:
        repository = self.require_managed(raw_path)
        self._state.exclude(repository, reason)
        return self._repository(repository)

    def include(self, raw_path: str) -> RepositoryCatalogEntry:
        repository = self.require_managed(raw_path)
        self._state.include(repository)
        return self._repository(repository)

    def exclusions(self) -> list[dict[str, str]]:
        return self._state.exclusions()

    def _repository(self, path: Path) -> RepositoryCatalogEntry:
        match = next(
            (entry for entry in self.list() if entry.repository.path.resolve() == path.resolve()),
            None,
        )
        if match is None:
            raise RepositoryNotManaged("Repository is no longer inside a configured UV Fleet location")
        return match
