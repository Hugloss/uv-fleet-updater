from __future__ import annotations

import os
from pathlib import Path

from uv_fleet.core.errors import TargetSelectionError
from uv_fleet.core.migration_detection import detect_migration_candidate
from uv_fleet.core.vocabulary import FleetScope, MigrationReadiness
from uv_fleet.core.models.migration import AdoptUvPreview
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.runtime.exclusions import canonical_path
from uv_fleet.runtime.state import LocalState, LocalStateReadView

_SKIP = {".git", ".venv", "node_modules", ".tox", ".cache", "dist", "build"}
_MAX_DEPTH = 5


class MigrationService:
    """Preview and select migration candidates from one pinned durable state cut."""

    def __init__(self, state: LocalState) -> None:
        self._state = state

    def preview(self) -> AdoptUvPreview:
        return self.preview_from(self._state.read_view())

    def preview_from(self, state: LocalStateReadView) -> AdoptUvPreview:
        candidates = [
            detect_migration_candidate(path)
            for path in self._repositories(state)
            if canonical_path(path) not in state.exclusions
        ]
        candidates.sort(key=lambda item: item.repository.name.casefold())
        return AdoptUvPreview(
            repositories=candidates,
            discovered=len(candidates),
            already_uv=sum(item.readiness is MigrationReadiness.ALREADY_UV for item in candidates),
            safe_automatic=sum(item.readiness is MigrationReadiness.SAFE_AUTOMATIC for item in candidates),
            review_required=sum(item.readiness is MigrationReadiness.REVIEW_REQUIRED for item in candidates),
            unsupported=sum(item.readiness is MigrationReadiness.UNSUPPORTED for item in candidates),
        )

    def safe_targets(self, state: LocalStateReadView, repository_ids: set[str] | None = None) -> list[RepositoryCatalogEntry]:
        selected = [
            item for item in self.preview_from(state).repositories
            if item.readiness is MigrationReadiness.SAFE_AUTOMATIC
            and (repository_ids is None or item.repository.repository_id in repository_ids)
        ]
        if repository_ids is not None:
            found = {item.repository.repository_id for item in selected}
            missing = repository_ids - found
            if missing:
                raise TargetSelectionError("Requested repositories are not safe automatic Adopt UV targets: " + ", ".join(sorted(missing)))
        if not selected:
            raise TargetSelectionError("No repositories are currently safe for automatic Adopt UV migration")
        return [RepositoryCatalogEntry(repository=item.repository, scope=FleetScope.INCLUDED) for item in selected]

    @staticmethod
    def _repositories(state: LocalStateReadView) -> list[Path]:
        found: set[Path] = set()
        for location in state.locations:
            root = location.expanduser().resolve()
            if not root.is_dir():
                continue
            for current, directories, _files in os.walk(root):
                path = Path(current)
                depth = len(path.relative_to(root).parts)
                directories[:] = [] if depth >= _MAX_DEPTH else [d for d in directories if d not in _SKIP and not d.startswith(".")]
                if (path / ".git").is_dir():
                    found.add(path)
                    directories[:] = []
        return sorted(found)
