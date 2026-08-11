from __future__ import annotations

from tests.factories.runtime_safety import proven_runtime_safety

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import time

import pytest

from tests.factories.repository_state import baseline_for

from uv_fleet.core.errors import InvalidRunTransition, JournalConflict, RuntimeSafetyStale, WorkflowExecutionActive, WorkflowExecutionStale, WorkflowNotFound
from uv_fleet.core.identity import workflow_step_fleet_run_id
from uv_fleet.core.models.repository import RepositoryCatalogEntry, RepositoryIdentity
from uv_fleet.core.models.workflow import WorkflowCreate, WorkflowStep
from uv_fleet.core.vocabulary import (
    FleetRunEventType,
    FleetRunStatus,
    FleetRunTerminalIntent,
    OperationAction,
    WorkflowExecutionStatus,
)
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.journal import Journal
from uv_fleet.runtime.workflow_definitions import WorkflowDefinitionStore
from uv_fleet.runtime.workflow_executions import WorkflowExecutionStore
from uv_fleet.services.fleet import FleetTargetSelection
from uv_fleet.services.run_manager import FleetRunManager


class _EmptyFleet:
    def __init__(self, database: LocalDatabase) -> None:
        self._database = database

    def target_selection(self, *args: object, **kwargs: object) -> FleetTargetSelection:
        del args, kwargs
        return FleetTargetSelection(state_revision=self._database.state_revision(), targets=())


class _UnusedExecutor:
    pass


def test_workflow_definition_admits_only_one_active_execution_under_concurrency(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "workflow-single-active.db")
    definitions = WorkflowDefinitionStore(database)
    executions = WorkflowExecutionStore(database)
    definition = definitions.create(
        WorkflowCreate(name="Single active", steps=[WorkflowStep(action=OperationAction.INIT)])
    )

    def begin(_: int) -> str:
        try:
            return executions.begin(definition, expected_state_revision=database.state_revision()).workflow_run_id
        except (WorkflowExecutionActive, RuntimeSafetyStale):
            return "busy"

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(begin, range(24)))

    admitted = [result for result in results if result != "busy"]
    assert len(admitted) == 1
    assert len(executions.active()) == 1
    assert executions.active()[0].workflow_run_id == admitted[0]


def test_workflow_step_claim_is_deterministic_under_concurrent_admission(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "workflow-claim.db")
    definitions = WorkflowDefinitionStore(database)
    executions = WorkflowExecutionStore(database)
    definition = definitions.create(WorkflowCreate(name="Atomic", steps=[WorkflowStep(action=OperationAction.INIT)]))
    execution = executions.begin(definition, expected_state_revision=database.state_revision())

    with ThreadPoolExecutor(max_workers=12) as pool:
        claimed = list(pool.map(lambda _: executions.claim_current_step(execution), range(24)))

    expected = workflow_step_fleet_run_id(execution.workflow_run_id, 0)
    assert {item.fleet_run_ids[0] for item in claimed} == {expected}
    stored = executions.get(execution.workflow_run_id)
    assert stored.fleet_run_ids == [expected]
    assert stored.state_revision == 1
    assert stored.status is WorkflowExecutionStatus.RUNNING


def test_workflow_compare_and_set_rejects_stale_writer(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "workflow-cas.db")
    definitions = WorkflowDefinitionStore(database)
    executions = WorkflowExecutionStore(database)
    definition = definitions.create(WorkflowCreate(name="CAS", steps=[WorkflowStep(action=OperationAction.INIT)]))
    execution = executions.begin(definition, expected_state_revision=database.state_revision())
    first = executions.get(execution.workflow_run_id)
    stale = executions.get(execution.workflow_run_id)

    saved = executions.save(first.model_copy(update={"attention_count": 1}))
    assert saved.state_revision == 1
    with pytest.raises(WorkflowExecutionStale):
        executions.save(stale.model_copy(update={"attention_count": 2}))
    assert executions.get(execution.workflow_run_id).attention_count == 1


def test_workflow_execution_plan_is_immutable_after_definition_change_or_delete(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "workflow-plan.db")
    definitions = WorkflowDefinitionStore(database)
    executions = WorkflowExecutionStore(database)
    definition = definitions.create(WorkflowCreate(name="Original", steps=[WorkflowStep(action=OperationAction.INIT)]))
    execution = executions.begin(definition, expected_state_revision=database.state_revision())

    definitions.replace(definition.workflow_id, WorkflowCreate(name="Changed", steps=[WorkflowStep(action=OperationAction.VERIFY)]))
    definitions.delete(definition.workflow_id)

    with pytest.raises(WorkflowNotFound):
        definitions.get(definition.workflow_id)
    stored = executions.get(execution.workflow_run_id)
    assert stored.plan.name == "Original"
    assert stored.plan.steps[0].action is OperationAction.INIT
    assert stored.plan.definition_updated_at == definition.updated_at


def test_fleet_run_admission_is_one_atomic_fact(tmp_path: Path) -> None:
    journal = Journal(LocalDatabase(tmp_path / "admission.db"))
    repository = RepositoryIdentity(name="api", path=tmp_path / "api")

    state = journal.admit_run("fleet-atomic", OperationAction.INIT, [repository])
    batch = journal.run_events("fleet-atomic")

    assert state.status is FleetRunStatus.QUEUED
    assert state.targets == [repository]
    assert journal.read_view().revision == 1
    assert [event.event_type for event in batch.events] == [FleetRunEventType.RUN_ADMITTED]


def test_fixed_fleet_run_identity_is_idempotent_after_first_admission(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "fixed-run.db")
    journal = Journal(database)
    execution = ExecutionCoordinator.for_database(database)
    manager = FleetRunManager(_EmptyFleet(database), _UnusedExecutor(), journal, execution, proven_runtime_safety(database))  # type: ignore[arg-type]
    try:
        first = manager.start(OperationAction.INIT, fleet_run_id="fleet-fixed")
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            detail = manager.get("fleet-fixed")
            if detail.run.status.terminal:
                break
            time.sleep(0.005)
        assert detail.run.status.terminal
        second = manager.start(OperationAction.INIT, fleet_run_id="fleet-fixed")
        events = manager.events("fleet-fixed").events
    finally:
        manager.shutdown(wait=True)

    assert first.fleet_run_id == second.fleet_run_id == "fleet-fixed"
    assert sum(event.event_type is FleetRunEventType.RUN_ADMITTED for event in events) == 1
    assert sum(event.event_type is FleetRunEventType.RUN_STARTED for event in events) == 1
    assert sum(event.event_type is FleetRunEventType.RUN_COMPLETED for event in events) == 1


class _RejectingSupervisor:
    def submit(self, fleet_run_id: str, work: object) -> None:
        del fleet_run_id, work
        raise RuntimeError("submission failed")

    def shutdown(self, *, wait: bool = False) -> None:
        del wait

    def snapshot(self, fleet_run_id: str) -> None:
        del fleet_run_id
        return None


def test_fixed_fleet_run_identity_rejects_different_operation_intent(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "fixed-run-conflict.db")
    journal = Journal(database)
    execution = ExecutionCoordinator.for_database(database)
    manager = FleetRunManager(_EmptyFleet(database), _UnusedExecutor(), journal, execution, proven_runtime_safety(database))  # type: ignore[arg-type]
    try:
        manager.start(OperationAction.INIT, fleet_run_id="fleet-fixed-conflict")
        manager.shutdown(wait=True)
        with pytest.raises(JournalConflict, match="another operation intent"):
            manager.start(OperationAction.VERIFY, fleet_run_id="fleet-fixed-conflict")
    finally:
        manager.shutdown(wait=True)


def test_submission_failure_terminalizes_once_and_releases_lease(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "submission-failure.db")
    journal = Journal(database)
    execution = ExecutionCoordinator.for_database(database)
    manager = FleetRunManager(
        _EmptyFleet(database),
        _UnusedExecutor(),
        journal,
        execution,
        proven_runtime_safety(database),
        supervisor=_RejectingSupervisor(),  # type: ignore[arg-type]
    )

    with pytest.raises(RuntimeError, match="submission failed"):
        manager.start(OperationAction.INIT, fleet_run_id="fleet-submit-failure")

    detail = manager.get("fleet-submit-failure")
    assert detail.run.status is FleetRunStatus.FAILED
    assert detail.run.failure is not None
    assert detail.run.failure.stage.value == "SUBMISSION"
    assert [event.event_type for event in manager.events("fleet-submit-failure").events] == [
        FleetRunEventType.RUN_ADMITTED,
        FleetRunEventType.RUN_FAILED,
    ]
    replacement = execution.reserve_direct(expected_state_revision=database.state_revision())
    execution.abandon(replacement)


def test_repository_claim_is_single_and_effect_start_is_separate(tmp_path: Path) -> None:
    journal = Journal(LocalDatabase(tmp_path / "repository-claim.db"))
    repository = RepositoryIdentity(name="api", path=tmp_path / "api")
    journal.admit_run("fleet-repo", OperationAction.INIT, [repository])
    journal.start_run("fleet-repo")

    def claim(_: int) -> bool:
        try:
            journal.claim_repository("fleet-repo", repository.repository_id, baseline=baseline_for(repository))
            return True
        except InvalidRunTransition:
            return False

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(claim, range(20)))

    assert sum(results) == 1
    events = journal.run_events("fleet-repo").events
    assert sum(event.event_type is FleetRunEventType.REPOSITORY_CLAIMED for event in events) == 1


def test_terminal_intents_are_serialized_to_one_terminal_fact(tmp_path: Path) -> None:
    journal = Journal(LocalDatabase(tmp_path / "terminal-race.db"))
    journal.admit_run("fleet-terminal", OperationAction.INIT, [])
    journal.start_run("fleet-terminal")

    intents = [FleetRunTerminalIntent.COMPLETE, FleetRunTerminalIntent.CANCEL] * 10
    with ThreadPoolExecutor(max_workers=12) as pool:
        states = list(pool.map(lambda intent: journal.terminalize_run("fleet-terminal", intent), intents))

    final = journal.read_view().run_detail("fleet-terminal")
    assert final is not None and final.run.status.terminal
    assert {state.status for state in states} <= {FleetRunStatus.COMPLETED, FleetRunStatus.CANCELLED}
    terminal_events = [
        event
        for event in journal.run_events("fleet-terminal").events
        if event.event_type in {FleetRunEventType.RUN_COMPLETED, FleetRunEventType.RUN_CANCELLED, FleetRunEventType.RUN_FAILED}
    ]
    assert len(terminal_events) == 1


def test_cancel_request_and_lease_flag_commit_or_rollback_together(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "cancel-atomic.db")
    journal = Journal(database)
    execution = ExecutionCoordinator.for_database(database)
    ticket = execution.reserve_fleet_with("fleet-cancel-atomic", expected_state_revision=database.state_revision(), mutate=lambda _connection: None)[0]
    journal.admit_run("fleet-cancel-atomic", OperationAction.INIT, [])
    journal.start_run("fleet-cancel-atomic")

    with execution.activate(ticket) as session:
        def fail_after_fact(connection):
            journal.request_cancel_in(connection, "fleet-cancel-atomic")
            raise RuntimeError("rollback")

        with pytest.raises(RuntimeError, match="rollback"):
            execution.request_cancel_with("fleet-cancel-atomic", fail_after_fact)
        assert journal.read_view().run_detail("fleet-cancel-atomic").run.status is FleetRunStatus.RUNNING  # type: ignore[union-attr]
        assert session.cancel_requested() is False

        state = execution.request_cancel_with(
            "fleet-cancel-atomic",
            lambda connection: journal.request_cancel_in(connection, "fleet-cancel-atomic"),
        )
        assert state.status is FleetRunStatus.CANCELLING
        assert session.cancel_requested() is True


def test_cancel_after_lease_loss_serializes_directly_to_cancelled(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "cancel-after-lease-loss.db")
    journal = Journal(database)
    execution = ExecutionCoordinator.for_database(database)
    manager = FleetRunManager(_EmptyFleet(database), _UnusedExecutor(), journal, execution, proven_runtime_safety(database))  # type: ignore[arg-type]
    journal.admit_run("fleet-lost-lease", OperationAction.INIT, [])
    journal.start_run("fleet-lost-lease")

    cancelled = manager.cancel("fleet-lost-lease")

    assert cancelled.status is FleetRunStatus.CANCELLED
    terminal_events = [
        event
        for event in manager.events("fleet-lost-lease").events
        if event.event_type in {
            FleetRunEventType.RUN_COMPLETED,
            FleetRunEventType.RUN_CANCELLED,
            FleetRunEventType.RUN_FAILED,
        }
    ]
    assert [event.event_type for event in terminal_events] == [FleetRunEventType.RUN_CANCELLED]
