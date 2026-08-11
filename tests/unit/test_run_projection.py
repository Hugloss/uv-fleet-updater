from datetime import timedelta
from pathlib import Path

import pytest

from tests.factories.repository_state import baseline_for
from tests.factories.operation_reports import make_operation_report
from uv_fleet.core.errors import ErrorKind, InvalidRunTransition
from uv_fleet.core.identity import repository_attempt_operation_id
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.run import FleetRunDetail, FleetRunEvent, FleetRunFailure
from uv_fleet.core.run_projection import project_fleet_run
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import FleetRunEventType, FleetRunFailureStage, FleetRunStatus, OperationAction


def _admitted(run_id: str, identity: RepositoryIdentity, *, generated_at):
    return FleetRunEvent(
        sequence=1,
        fleet_run_id=run_id,
        event_type=FleetRunEventType.RUN_ADMITTED,
        action=OperationAction.INIT,
        targets=[identity],
        generated_at=generated_at,
    )


def test_projection_derives_full_run_state_from_event_stream(tmp_path: Path) -> None:
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    operation_id = repository_attempt_operation_id("fleet-projection", identity.repository_id)
    report = make_operation_report(
        identity,
        OperationAction.INIT,
        fleet_run_id="fleet-projection",
        operation_id=operation_id,
    )
    now = utc_now()
    events = [
        _admitted("fleet-projection", identity, generated_at=now),
        FleetRunEvent(sequence=2, fleet_run_id="fleet-projection", event_type=FleetRunEventType.RUN_STARTED, generated_at=now),
        FleetRunEvent(sequence=3, fleet_run_id="fleet-projection", event_type=FleetRunEventType.REPOSITORY_CLAIMED, repository_id=identity.repository_id, operation_id=operation_id, baseline=baseline_for(identity), generated_at=now),
        FleetRunEvent(sequence=4, fleet_run_id="fleet-projection", event_type=FleetRunEventType.REPOSITORY_EFFECT_STARTED, repository_id=identity.repository_id, operation_id=operation_id, generated_at=now),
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
    admitted = _admitted("fleet-bad", identity, generated_at=now)
    bad_sequence = FleetRunEvent(sequence=3, fleet_run_id="fleet-bad", event_type=FleetRunEventType.RUN_STARTED, generated_at=now)
    with pytest.raises(InvalidRunTransition, match="contiguous"):
        project_fleet_run([admitted, bad_sequence], lambda _: None)

    reversed_time = FleetRunEvent(sequence=2, fleet_run_id="fleet-bad", event_type=FleetRunEventType.RUN_STARTED, generated_at=now - timedelta(seconds=1))
    with pytest.raises(InvalidRunTransition, match="nondecreasing"):
        project_fleet_run([admitted, reversed_time], lambda _: None)


def test_projection_rejects_event_after_terminal_state(tmp_path: Path) -> None:
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    now = utc_now()
    events = [
        _admitted("fleet-terminal", identity, generated_at=now),
        FleetRunEvent(
            sequence=2,
            fleet_run_id="fleet-terminal",
            event_type=FleetRunEventType.RUN_FAILED,
            failure=FleetRunFailure(code="TEST_FAILURE", kind=ErrorKind.INTERNAL, stage=FleetRunFailureStage.EXECUTION, message="boom"),
            generated_at=now,
        ),
        FleetRunEvent(
            sequence=3,
            fleet_run_id="fleet-terminal",
            event_type=FleetRunEventType.RUN_FAILED,
            failure=FleetRunFailure(code="TEST_FAILURE", kind=ErrorKind.INTERNAL, stage=FleetRunFailureStage.EXECUTION, message="again"),
            generated_at=now,
        ),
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
            event_type=FleetRunEventType.RUN_ADMITTED,
            action=OperationAction.INIT,
            targets=[identity],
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
        _admitted("fleet-cancel", identity, generated_at=now),
        FleetRunEvent(sequence=2, fleet_run_id="fleet-cancel", event_type=FleetRunEventType.RUN_STARTED, generated_at=now),
        FleetRunEvent(sequence=3, fleet_run_id="fleet-cancel", event_type=FleetRunEventType.RUN_CANCEL_REQUESTED, generated_at=now),
        FleetRunEvent(sequence=4, fleet_run_id="fleet-cancel", event_type=FleetRunEventType.RUN_CANCELLED, generated_at=now),
    ]

    state = project_fleet_run(events, lambda _: None)

    assert state.status is FleetRunStatus.CANCELLED
    assert state.cancel_requested_at == now
    assert state.finished_at == now
    assert state.progress.completed == 0


def test_run_detail_rejects_progress_that_disagrees_with_operation_verdicts(tmp_path: Path) -> None:
    identity = RepositoryIdentity(name="api", path=tmp_path / "api")
    operation_id = repository_attempt_operation_id("fleet-detail", identity.repository_id)
    report = make_operation_report(
        identity,
        OperationAction.INIT,
        fleet_run_id="fleet-detail",
        operation_id=operation_id,
    )
    now = utc_now()
    events = [
        _admitted("fleet-detail", identity, generated_at=now),
        FleetRunEvent(sequence=2, fleet_run_id="fleet-detail", event_type=FleetRunEventType.RUN_STARTED, generated_at=now),
        FleetRunEvent(sequence=3, fleet_run_id="fleet-detail", event_type=FleetRunEventType.REPOSITORY_CLAIMED, repository_id=identity.repository_id, operation_id=operation_id, baseline=baseline_for(identity), generated_at=now),
        FleetRunEvent(sequence=4, fleet_run_id="fleet-detail", event_type=FleetRunEventType.REPOSITORY_EFFECT_STARTED, repository_id=identity.repository_id, operation_id=operation_id, generated_at=now),
        FleetRunEvent(sequence=5, fleet_run_id="fleet-detail", event_type=FleetRunEventType.REPOSITORY_COMPLETED, operation_id=report.provenance.operation_id, generated_at=now),
        FleetRunEvent(sequence=6, fleet_run_id="fleet-detail", event_type=FleetRunEventType.RUN_COMPLETED, generated_at=now),
    ]
    state = project_fleet_run(events, lambda operation_id: report if operation_id == report.provenance.operation_id else None)
    bad_progress = state.progress.model_copy(update={"succeeded": 0, "needs_attention": 1})
    bad_state = state.model_copy(update={"progress": bad_progress})

    with pytest.raises(ValueError, match="attention progress"):
        FleetRunDetail(run=bad_state, operations=[report])
