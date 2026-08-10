from pathlib import Path

from uv_fleet.core.vocabulary import ExecutionStatus, OperationAction, Verdict
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationExecution, OperationReport
from uv_fleet.core.models.provenance import create_operation_provenance
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.coordinator import ExecutionCoordinator
from uv_fleet.runtime.execution import ExecutionLeaseManager
from uv_fleet.runtime.journal import Journal
from uv_fleet.services.operations import OperationService


class FakeRunner:
    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None = None,
        cancel_requested: object = None,
    ) -> OperationExecution:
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


def test_operation_service_commits_direct_operation_to_session_journal(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    repository = tmp_path / "repo"
    result = OperationService(FakeRunner(), journal, ExecutionCoordinator(ExecutionLeaseManager(database))).run(
        repository,
        OperationAction.PLAN,
    )

    operation_id = result.report.provenance.operation_id
    assert result.report.provenance.fleet_run_id is None
    assert journal.require_operation(operation_id) == result.report
    current = journal.current(repository, OperationAction.PLAN)
    assert current is not None and current.report == result.report


def test_operation_service_atomically_commits_fleet_result(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    leases = ExecutionLeaseManager(database)
    repository = tmp_path / "repo"
    identity = RepositoryIdentity(name=repository.name, path=repository)
    execution = ExecutionCoordinator(leases)
    ticket = execution.reserve_fleet("fleet-123")
    journal.create_run("fleet-123", OperationAction.PLAN)
    journal.capture_targets("fleet-123", [identity])
    journal.start_run("fleet-123")
    journal.start_repository("fleet-123", identity.repository_id)

    with execution.activate(ticket) as session:
        result = OperationService(FakeRunner(), journal, execution).run(
            repository,
            OperationAction.PLAN,
            fleet_run_id="fleet-123",
            fleet_execution=session,
        )

    detail = journal.read_view().run_detail("fleet-123")
    assert detail is not None
    assert detail.run.progress.completed == 1
    assert detail.operations == [result.report]
