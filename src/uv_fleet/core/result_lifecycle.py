from __future__ import annotations

from uv_fleet.core.capabilities import action_invalidates
from uv_fleet.core.models.enums import OperationAction, ResultFreshness


def result_freshness(
    action: OperationAction,
    later_actions: list[OperationAction],
) -> ResultFreshness:
    """Derive freshness from immutable operation chronology and capability policy."""
    if any(action_invalidates(later, action) for later in later_actions):
        return ResultFreshness.STALE
    return ResultFreshness.CURRENT
