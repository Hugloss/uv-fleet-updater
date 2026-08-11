from __future__ import annotations

from pathlib import Path

import pytest

from uv_fleet.core.errors import RuntimeSafetyStale
from uv_fleet.core.models.workflow import WorkflowCreate, WorkflowStep
from uv_fleet.core.vocabulary import FleetRunEventType, OperationAction, RuntimeSafetyStatus
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.direct_attempts import DirectOperationAttemptStore
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.journal import Journal
from uv_fleet.runtime.safety import RuntimeSafetyGate
from uv_fleet.runtime.state import LocalState
from uv_fleet.runtime.workflow_definitions import WorkflowDefinitionStore
from uv_fleet.runtime.workflow_executions import WorkflowExecutionStore
from uv_fleet.services.invariant_auditor import SystemInvariantAuditor
from uv_fleet.services.runtime_safety import RuntimeSafetyService


def _safety_stack(database: LocalDatabase) -> tuple[RuntimeSafetyService, SystemInvariantAuditor]:
    journal = Journal(database)
    execution = ExecutionCoordinator.for_database(database)
    attempts = DirectOperationAttemptStore(database)
    workflows = WorkflowExecutionStore(database)
    auditor = SystemInvariantAuditor(database, journal, execution, attempts, workflows)
    service = RuntimeSafetyService(auditor, RuntimeSafetyGate())
    service.refresh()
    return service, auditor


def test_runtime_safety_proof_is_bound_to_durable_and_journal_revisions(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    state = LocalState(database)
    service, _ = _safety_stack(database)

    initial = service.proof()
    assert initial.status is RuntimeSafetyStatus.PROVEN_SAFE
    assert initial.state_revision == database.state_revision() == 0
    assert initial.journal_revision == 0

    root = tmp_path / "repos"
    root.mkdir()
    state.add_location(root)

    refreshed = service.admit_effects()
    assert service.effects_allowed()
    assert refreshed.status is RuntimeSafetyStatus.PROVEN_SAFE
    assert refreshed.state_revision == database.state_revision() == 1
    assert refreshed.journal_revision == 0
    assert refreshed.checked_at != initial.checked_at or refreshed.state_revision != initial.state_revision


def test_invariant_auditor_fails_closed_when_no_stable_revision_can_be_proved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    _, auditor = _safety_stack(database)
    revision = 0

    def moving_revision() -> int:
        nonlocal revision
        revision += 1
        return revision

    monkeypatch.setattr(database, "state_revision", moving_revision)
    unstable_auditor = SystemInvariantAuditor(
        database,
        Journal(database),
        ExecutionCoordinator.for_database(database),
        DirectOperationAttemptStore(database),
        WorkflowExecutionStore(database),
        max_snapshot_attempts=2,
    )
    unstable = unstable_auditor.audit()
    service = RuntimeSafetyService(unstable_auditor, RuntimeSafetyGate())
    service.refresh()

    assert not service.effects_allowed()
    assert not unstable.healthy
    assert [finding.code for finding in unstable.findings] == ["SAFETY_PROOF_UNSTABLE"]
    assert unstable.state_revision > 0


def test_direct_lease_admission_rejects_a_stale_proof_without_creating_a_lease(
    tmp_path: Path,
) -> None:
    path = tmp_path / "state.db"
    first = LocalDatabase(path)
    second = LocalDatabase(path)
    execution = ExecutionCoordinator.for_database(first)
    proved_revision = first.state_revision()

    root = tmp_path / "repos"
    root.mkdir()
    LocalState(second).add_location(root)

    with pytest.raises(RuntimeSafetyStale, match="expected revision"):
        execution.reserve_direct(expected_state_revision=proved_revision)

    assert execution.active_lease() is None


def test_fleet_lease_and_run_admission_commit_or_rollback_together(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    execution = ExecutionCoordinator.for_database(database)
    before = database.state_revision()

    def fail(_connection):
        raise RuntimeError("admission failed")

    with pytest.raises(RuntimeError, match="admission failed"):
        execution.reserve_fleet_with(
            "fleet-atomic-admission",
            expected_state_revision=before,
            mutate=fail,
        )

    assert database.state_revision() == before
    assert execution.active_lease() is None
    assert journal.read_view().run_detail("fleet-atomic-admission") is None

    ticket, state = execution.reserve_fleet_with(
        "fleet-atomic-admission",
        expected_state_revision=before,
        mutate=lambda connection: journal.admit_run_in(
            connection,
            "fleet-atomic-admission",
            OperationAction.INIT,
            [],
        ),
    )
    assert state.fleet_run_id == "fleet-atomic-admission"
    assert database.state_revision() == before + 1
    assert execution.active_lease() is not None
    events = journal.run_events("fleet-atomic-admission").events
    assert [event.event_type for event in events] == [FleetRunEventType.RUN_ADMITTED]
    execution.abandon(ticket)


def test_workflow_admission_cas_rejects_definition_cut_that_became_stale(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    definitions = WorkflowDefinitionStore(database)
    executions = WorkflowExecutionStore(database)
    definition = definitions.create(
        WorkflowCreate(name="Atomic", steps=[WorkflowStep(action=OperationAction.INIT)])
    )
    proved_revision = database.state_revision()

    definitions.create(
        WorkflowCreate(name="Concurrent change", steps=[WorkflowStep(action=OperationAction.INIT)])
    )

    with pytest.raises(RuntimeSafetyStale):
        executions.begin(definition, expected_state_revision=proved_revision)

    assert executions.active() == []
