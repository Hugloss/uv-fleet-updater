from __future__ import annotations

from uv_fleet.core.models.fleet import FleetRepository
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.core.projections import build_fleet_repository, build_operation_state
from uv_fleet.core.vocabulary import FleetScope, OperationAction
from uv_fleet.runtime.journal_view import JournalReadView

_FLEET_STATE_ACTIONS = (
    OperationAction.INIT,
    OperationAction.PLAN,
    OperationAction.UPDATE,
    OperationAction.VERIFY,
)


def repository_view(entry: RepositoryCatalogEntry, journal: JournalReadView) -> FleetRepository:
    """Project one catalog entry from one pinned journal read cut."""
    if entry.scope is FleetScope.EXCLUDED:
        return build_fleet_repository(entry)
    current = journal.current_actions(entry.repository.path, _FLEET_STATE_ACTIONS)
    states = {
        action: build_operation_state(value.report, value.freshness)
        for action, value in current.items()
    }
    return build_fleet_repository(
        entry,
        init=states.get(OperationAction.INIT),
        plan=states.get(OperationAction.PLAN),
        update=states.get(OperationAction.UPDATE),
        verify=states.get(OperationAction.VERIFY),
    )
