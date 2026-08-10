from datetime import timedelta
from pathlib import Path

import pytest

from tests.helpers import make_operation_report
from uv_fleet.core.errors import InvalidRunTransition
from uv_fleet.core.vocabulary import FleetRunEventType, FleetRunStatus, OperationAction
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.run import FleetRunDetail, FleetRunEvent
from uv_fleet.core.run_projection import project_fleet_run
from uv_fleet.core.time import utc_now


def test_projection_derives_full_run_state_from_event_stream(tmp_path: Path) -> None:
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    report = make_operation_report(
        identity,
        OperationAction.INIT,
        fleet_run_id="fleet-projection"
    )
    now = utc_now()
    events = [
        FleetRunEvent(sequence=1, fleet_run_id="fleet-projection", event_type=FleetRunEventType.RUN_QUEUED, action=OperationAction.INIT, generated_at=now),
        FleetRunEvent(sequence=2, fleet_run_id="fleet-projection", event_type=FleetRunEventType.TARGETS_CAPTURED, targets=[identity], generated_at=now),
        FleetRunEvent(sequence=3, fleet_run_id="fleet-projection", event_type=FleetRunEventType.RUN_STARTED, generated_at=now),
        FleetRunEvent(sequence=4, fleet_run_id="fleet-projection", event_type=FleetRunEventType.REPOSITORY_STARTED, repository_id=identity.repository_id, generated_at=now),
        FleetRunEvent(sequence=5, fleet_run_id="fleet-projection", event_type=FleetRunEventType.REPOSITORY_COMPLETED, operation_id=report.provenance.operation_id, generated_at=now),
        FleetRunEvent(sequence=6, fleet_run_id="fleet-projection", event_type=FleetRunEventType.RUN_COMPLETED, generated_at=now),
    ]

    state = project_fleet_run(events, lambda operation_id: report if operation_id == report.provenance.operation_id else None)

    assert state.status is FleetRunStatus.COMPLETED
    assert state.action is OperationAction.INIT
    assert state.targets == [identity]
    assert state.progress.total == 1
    assert state.progress.completed == 1
    assert state.progress.succeeded == 1


def test_projection_rejects_non_contiguous_or_time_reversed_history(tmp_path: Path) -> None:
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    now = utc_now()
    queued = FleetRunEvent(sequence=1, fleet_run_id="fleet-bad", event_type=FleetRunEventType.RUN_QUEUED, action=OperationAction.INIT, generated_at=now)
    bad_sequence = FleetRunEvent(sequence=3, fleet_run_id="fleet-bad", event_type=FleetRunEventType.TARGETS_CAPTURED, targets=[identity], generated_at=now)
    with pytest.raises(InvalidRunTransition, match="contiguous"):
        project_fleet_run([queued, bad_sequence], lambda _: None)

    reversed_time = FleetRunEvent(sequence=2, fleet_run_id="fleet-bad", event_type=FleetRunEventType.TARGETS_CAPTURED, targets=[identity], generated_at=now - timedelta(seconds=1))
    with pytest.raises(InvalidRunTransition, match="nondecreasing"):
        project_fleet_run([queued, reversed_time], lambda _: None)


def test_projection_rejects_event_after_terminal_state() -> None:
    now = utc_now()
    events = [
        FleetRunEvent(sequence=1, fleet_run_id="fleet-terminal", event_type=FleetRunEventType.RUN_QUEUED, action=OperationAction.INIT, generated_at=now),
        FleetRunEvent(sequence=2, fleet_run_id="fleet-terminal", event_type=FleetRunEventType.RUN_FAILED, error="boom", generated_at=now),
        FleetRunEvent(sequence=3, fleet_run_id="fleet-terminal", event_type=FleetRunEventType.RUN_FAILED, error="again", generated_at=now),
    ]
    with pytest.raises(InvalidRunTransition, match="terminal"):
        project_fleet_run(events, lambda _: None)


def test_event_payloads_reject_copied_or_wrong_lifecycle_facts(tmp_path: Path) -> None:
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    now = utc_now()
    with pytest.raises(ValueError, match="payload must contain exactly"):
        FleetRunEvent(
            sequence=1,
            fleet_run_id="fleet-payload",
            event_type=FleetRunEventType.RUN_QUEUED,
            action=OperationAction.INIT,
            repository_id=identity.repository_id,
            generated_at=now,
        )
    with pytest.raises(ValueError, match="payload must contain exactly"):
        FleetRunEvent(
            sequence=2,
            fleet_run_id="fleet-payload",
            event_type=FleetRunEventType.REPOSITORY_COMPLETED,
            operation_id="op-1",
            repository_id=identity.repository_id,
            generated_at=now,
        )


def test_projection_models_cancellation_as_first_class_terminal_lifecycle(tmp_path: Path) -> None:
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    now = utc_now()
    events = [
        FleetRunEvent(sequence=1, fleet_run_id="fleet-cancel", event_type=FleetRunEventType.RUN_QUEUED, action=OperationAction.INIT, generated_at=now),
        FleetRunEvent(sequence=2, fleet_run_id="fleet-cancel", event_type=FleetRunEventType.TARGETS_CAPTURED, targets=[identity], generated_at=now),
        FleetRunEvent(sequence=3, fleet_run_id="fleet-cancel", event_type=FleetRunEventType.RUN_STARTED, generated_at=now),
        FleetRunEvent(sequence=4, fleet_run_id="fleet-cancel", event_type=FleetRunEventType.RUN_CANCEL_REQUESTED, generated_at=now),
        FleetRunEvent(sequence=5, fleet_run_id="fleet-cancel", event_type=FleetRunEventType.RUN_CANCELLED, generated_at=now),
    ]

    state = project_fleet_run(events, lambda _: None)

    assert state.status is FleetRunStatus.CANCELLED
    assert state.cancel_requested_at == now
    assert state.finished_at == now
    assert state.progress.completed == 0


def test_run_detail_rejects_progress_that_disagrees_with_operation_verdicts(tmp_path: Path) -> None:
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    report = make_operation_report(identity, OperationAction.INIT, fleet_run_id="fleet-detail")
    now = utc_now()
    events = [
        FleetRunEvent(sequence=1, fleet_run_id="fleet-detail", event_type=FleetRunEventType.RUN_QUEUED, action=OperationAction.INIT, generated_at=now),
        FleetRunEvent(sequence=2, fleet_run_id="fleet-detail", event_type=FleetRunEventType.TARGETS_CAPTURED, targets=[identity], generated_at=now),
        FleetRunEvent(sequence=3, fleet_run_id="fleet-detail", event_type=FleetRunEventType.RUN_STARTED, generated_at=now),
        FleetRunEvent(sequence=4, fleet_run_id="fleet-detail", event_type=FleetRunEventType.REPOSITORY_STARTED, repository_id=identity.repository_id, generated_at=now),
        FleetRunEvent(sequence=5, fleet_run_id="fleet-detail", event_type=FleetRunEventType.REPOSITORY_COMPLETED, operation_id=report.provenance.operation_id, generated_at=now),
        FleetRunEvent(sequence=6, fleet_run_id="fleet-detail", event_type=FleetRunEventType.RUN_COMPLETED, generated_at=now),
    ]
    state = project_fleet_run(events, lambda operation_id: report if operation_id == report.provenance.operation_id else None)
    bad_progress = state.progress.model_copy(update={"succeeded": 0, "needs_attention": 1})
    bad_state = state.model_copy(update={"progress": bad_progress})

    with pytest.raises(ValueError, match="attention progress"):
        FleetRunDetail(run=bad_state, operations=[report])
