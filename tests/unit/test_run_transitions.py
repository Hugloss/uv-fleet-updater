from __future__ import annotations

import pytest

from uv_fleet.core.errors import InvalidRunTransition
from uv_fleet.core.run_transitions import transition_for
from uv_fleet.core.vocabulary import FleetRunEventType, FleetRunStatus


def test_transition_table_exposes_run_lifecycle_as_domain_policy() -> None:
    assert transition_for(FleetRunStatus.QUEUED, FleetRunEventType.RUN_STARTED).next_status is FleetRunStatus.RUNNING
    assert transition_for(FleetRunStatus.RUNNING, FleetRunEventType.RUN_CANCEL_REQUESTED).next_status is FleetRunStatus.CANCELLING
    assert transition_for(FleetRunStatus.CANCELLING, FleetRunEventType.RUN_CANCELLED).next_status is FleetRunStatus.CANCELLED


def test_transition_table_rejects_invalid_and_terminal_sequences() -> None:
    with pytest.raises(InvalidRunTransition, match="not valid from QUEUED"):
        transition_for(FleetRunStatus.QUEUED, FleetRunEventType.RUN_COMPLETED)
    with pytest.raises(InvalidRunTransition, match="terminal"):
        transition_for(FleetRunStatus.COMPLETED, FleetRunEventType.RUN_FAILED)
