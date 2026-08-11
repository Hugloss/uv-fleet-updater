from __future__ import annotations

from dataclasses import dataclass

from uv_fleet.core.errors import InvalidRunTransition
from uv_fleet.core.vocabulary import FleetRunEventType, FleetRunStatus


@dataclass(frozen=True, slots=True)
class RunTransition:
    event_type: FleetRunEventType
    allowed_from: frozenset[FleetRunStatus]
    next_status: FleetRunStatus | None = None


RUN_TRANSITIONS: dict[FleetRunEventType, RunTransition] = {
    FleetRunEventType.RUN_STARTED: RunTransition(
        FleetRunEventType.RUN_STARTED,
        frozenset({FleetRunStatus.QUEUED}),
        FleetRunStatus.RUNNING,
    ),
    FleetRunEventType.REPOSITORY_CLAIMED: RunTransition(
        FleetRunEventType.REPOSITORY_CLAIMED,
        frozenset({FleetRunStatus.RUNNING}),
    ),
    FleetRunEventType.REPOSITORY_EFFECT_STARTED: RunTransition(
        FleetRunEventType.REPOSITORY_EFFECT_STARTED,
        frozenset({FleetRunStatus.RUNNING}),
    ),
    FleetRunEventType.REPOSITORY_COMPLETED: RunTransition(
        FleetRunEventType.REPOSITORY_COMPLETED,
        frozenset({FleetRunStatus.RUNNING, FleetRunStatus.CANCELLING}),
    ),
    FleetRunEventType.RUN_CANCEL_REQUESTED: RunTransition(
        FleetRunEventType.RUN_CANCEL_REQUESTED,
        frozenset({FleetRunStatus.QUEUED, FleetRunStatus.RUNNING}),
        FleetRunStatus.CANCELLING,
    ),
    FleetRunEventType.RUN_COMPLETED: RunTransition(
        FleetRunEventType.RUN_COMPLETED,
        frozenset({FleetRunStatus.RUNNING}),
        FleetRunStatus.COMPLETED,
    ),
    FleetRunEventType.RUN_CANCELLED: RunTransition(
        FleetRunEventType.RUN_CANCELLED,
        frozenset({FleetRunStatus.QUEUED, FleetRunStatus.RUNNING, FleetRunStatus.CANCELLING}),
        FleetRunStatus.CANCELLED,
    ),
    FleetRunEventType.RUN_FAILED: RunTransition(
        FleetRunEventType.RUN_FAILED,
        frozenset({FleetRunStatus.QUEUED, FleetRunStatus.RUNNING, FleetRunStatus.CANCELLING}),
        FleetRunStatus.FAILED,
    ),
}


def transition_for(status: FleetRunStatus, event_type: FleetRunEventType) -> RunTransition:
    if status.terminal:
        raise InvalidRunTransition("Fleet run event stream cannot continue after a terminal event")
    if event_type is FleetRunEventType.RUN_ADMITTED:
        raise InvalidRunTransition("Fleet run event stream can contain only one RUN_ADMITTED event")
    rule = RUN_TRANSITIONS[event_type]
    if status not in rule.allowed_from:
        allowed = ", ".join(sorted(item.value for item in rule.allowed_from))
        raise InvalidRunTransition(
            f"{event_type.value} is not valid from {status.value}; allowed states: {allowed}"
        )
    return rule
