from tests.factories.runtime_safety import proven_runtime_safety
from pathlib import Path

import pytest

from tests.factories.repository_state import baseline_for

from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationExecution, OperationReport
from uv_fleet.core.models.provenance import create_operation_provenance
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.vocabulary import ExecutionStatus, OperationAction, Verdict
from uv_fleet.core.capability_registry import resolve_capability_intent
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.direct_attempts import DirectOperationAttemptStore
from uv_fleet.runtime.journal import Journal
from uv_fleet.services.capability_executor import CapabilityExecutor
from tests.fakes.capability_adapters import FixedCapabilityAdapterResolver, RunnerAdapterStub


class FakeRunner:
    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None = None,
        cancel_requested: object = None,
        target: object = None,
    ) -> OperationExecution:
        del cancel_requested, target
        identity = RepositoryIdentity(name=repository.name, path=repository)
        report = OperationReport(
            action=action,
            provenance=create_operation_provenance(identity, fleet_run_id=fleet_run_id),
            repository=identity,
            execution_status=ExecutionStatus.COMPLETED,
            repository_verdict=Verdict.READY,
            reason_code=ReasonCode.READY,
        )
        return OperationExecution(returncode=0, stdout="ok", stderr="", report=report)


def _executor(database: LocalDatabase, journal: Journal) -> tuple[ExecutionCoordinator, CapabilityExecutor]:
    execution = ExecutionCoordinator.for_database(database)
    adapter = RunnerAdapterStub(FakeRunner())
    executor = CapabilityExecutor(journal, execution, FixedCapabilityAdapterResolver(adapter), direct_attempts=DirectOperationAttemptStore(database), runtime_safety=proven_runtime_safety(database))
    return execution, executor


def test_capability_executor_commits_direct_operation_to_session_journal(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    _, executor = _executor(database, journal)
    repository = tmp_path / "repo"

    result = executor.run_direct(repository, OperationAction.PLAN)

    operation_id = result.report.provenance.operation_id
    assert result.report.provenance.fleet_run_id is None
    assert journal.require_operation(operation_id) == result.report
    current = journal.current(repository, OperationAction.PLAN)
    assert current is not None and current.report == result.report


def test_capability_executor_atomically_commits_fleet_result(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    execution, executor = _executor(database, journal)
    repository = tmp_path / "repo"
    identity = RepositoryIdentity(name=repository.name, path=repository)
    ticket = execution.reserve_fleet_with("fleet-123", expected_durable_revision=database.durable_revision(), mutate=lambda _connection: None)[0]
    journal.admit_run("fleet-123", OperationAction.PLAN, [identity])
    journal.start_run("fleet-123")
    operation_id = journal.claim_repository("fleet-123", identity.repository_id, baseline=baseline_for(identity))
    journal.start_repository_effect("fleet-123", identity.repository_id, operation_id)

    with execution.activate(ticket) as session:
        result = executor.run_fleet(
            repository,
            resolve_capability_intent(OperationAction.PLAN),
            fleet_run_id="fleet-123",
            operation_id=operation_id,
            session=session,
            cancel_requested=session.cancel_requested,
        )

    detail = journal.read_view().run_detail("fleet-123")
    assert detail is not None
    assert detail.run.progress.completed == 1
    assert detail.operations == [result.report]


def test_executor_rechecks_lease_after_adapter_before_journal_commit(tmp_path: Path) -> None:
    from uv_fleet.core.ports.capability_adapter import CapabilityExecutionRequest
    from uv_fleet.core.errors import OwnershipLost

    database = LocalDatabase(tmp_path / "lost-owner.db")
    journal = Journal(database)
    execution = ExecutionCoordinator.for_database(database)
    captured: list[OperationReport] = []

    class LeaseDestroyingAdapter:
        def execute(self, request: CapabilityExecutionRequest) -> OperationExecution:
            identity = RepositoryIdentity(name=request.repository.name, path=request.repository)
            report = OperationReport(
                action=request.action,
                provenance=create_operation_provenance(identity, fleet_run_id=request.fleet_run_id),
                repository=identity,
                execution_status=ExecutionStatus.COMPLETED,
                repository_verdict=Verdict.READY,
                reason_code=ReasonCode.READY,
            )
            captured.append(report)
            with database.transaction(write=True, revisioned=False) as connection:
                connection.execute("DELETE FROM execution_lease WHERE singleton = 1")
            return OperationExecution(returncode=0, stdout="ok", stderr="", report=report)

    adapter = LeaseDestroyingAdapter()
    executor = CapabilityExecutor(journal, execution, FixedCapabilityAdapterResolver(adapter), direct_attempts=DirectOperationAttemptStore(database), runtime_safety=proven_runtime_safety(database))

    with pytest.raises(OwnershipLost):
        executor.run_direct(tmp_path / "repo", OperationAction.PLAN)

    assert len(captured) == 1
    assert journal.operation(captured[0].provenance.operation_id) is None
