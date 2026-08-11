from __future__ import annotations

from uv_fleet.core.errors import TargetSelectionError
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.projections import FleetProjectionContext, build_review_preparation
from uv_fleet.core.vocabulary import FleetScope
from uv_fleet.runtime.state import LocalStateReadView
from uv_fleet.services.fleet_projection import repository_view
from uv_fleet.services.migration import MigrationService
from uv_fleet.services.repositories import RepositoryService


class ProjectionTargetSelection:
    def __init__(self, repositories: RepositoryService, migration: MigrationService) -> None:
        self._repositories = repositories
        self._migration = migration

    def migration_safe(self, state: LocalStateReadView, _target: OperationTarget | None) -> list[RepositoryCatalogEntry]:
        return self._migration.safe_targets(state, None)

    def review_ready(self, state: LocalStateReadView, target: OperationTarget | None) -> list[RepositoryCatalogEntry]:
        catalog = self._repositories.list(state)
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
            entry for entry in catalog
            if entry.scope is FleetScope.INCLUDED and entry.repository.repository_id in reviewable_ids
        ]
        if not selected:
            raise TargetSelectionError("No repositories have verified dependency changes ready for review")
        return selected
