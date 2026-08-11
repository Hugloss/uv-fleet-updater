from __future__ import annotations

from datetime import timedelta

from uv_fleet.core.models.workflow import WorkflowDefinition, WorkflowExecution
from uv_fleet.core.time import utc_now


def workflow_is_due(
    definition: WorkflowDefinition,
    latest: WorkflowExecution | None,
    startup_seen: set[str],
) -> bool:
    if not definition.enabled:
        return False
    due_startup = definition.run_on_start and definition.workflow_id not in startup_seen
    due_interval = definition.interval_minutes is not None and (
        latest is None or utc_now() >= latest.started_at + timedelta(minutes=definition.interval_minutes)
    )
    return due_startup or due_interval
