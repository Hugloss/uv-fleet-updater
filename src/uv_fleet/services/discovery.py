from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from uv_fleet.core.models.enums import FleetScope
from uv_fleet.core.models.repository import RepositoryCatalogEntry, RepositoryIdentity
from uv_fleet.integrations.exclusions import canonical_path

SKIP_DIRECTORIES = {".git", ".venv", "node_modules", ".tox", ".cache", "dist", "build"}
MAX_DISCOVERY_DEPTH = 5


class DiscoveryService:
    """Discover repository identity and fleet scope only; never infer readiness."""

    def discover(
        self,
        locations: list[Path] | tuple[Path, ...],
        exclusions: Mapping[str, Mapping[str, str]],
    ) -> list[RepositoryCatalogEntry]:
        repositories: dict[Path, RepositoryCatalogEntry] = {}
        for location in locations:
            for candidate in self._candidates(location):
                if candidate in repositories:
                    continue
                repositories[candidate] = self._describe(candidate, exclusions)
        return sorted(repositories.values(), key=lambda item: item.repository.name.casefold())

    @staticmethod
    def _describe(
        candidate: Path,
        exclusions: Mapping[str, Mapping[str, str]],
    ) -> RepositoryCatalogEntry:
        exclusion = exclusions.get(canonical_path(candidate))
        return RepositoryCatalogEntry(
            repository=RepositoryIdentity(name=candidate.name, path=candidate),
            scope=FleetScope.EXCLUDED if exclusion is not None else FleetScope.INCLUDED,
            exclusion_reason=exclusion.get("reason") if exclusion is not None else None,
            excluded_at=exclusion.get("excluded_at") if exclusion is not None else None,
        )

    def _candidates(self, location: Path) -> list[Path]:
        location = location.expanduser().resolve()
        if not location.is_dir():
            return []
        candidates: list[Path] = []
        for current, directories, files in os.walk(location):
            path = Path(current)
            self._prune(location, path, directories)
            if "pyproject.toml" not in files or not (path / ".git").exists():
                continue
            candidates.append(path)
            directories[:] = []
        return candidates

    @staticmethod
    def _prune(location: Path, current: Path, directories: list[str]) -> None:
        depth = len(current.relative_to(location).parts)
        if depth >= MAX_DISCOVERY_DEPTH:
            directories[:] = []
            return
        directories[:] = [
            name
            for name in directories
            if name not in SKIP_DIRECTORIES and not name.startswith(".")
        ]
