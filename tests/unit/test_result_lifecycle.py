from pathlib import Path

from uv_fleet.core.models.enums import ExecutionStatus, OperationAction, ResultFreshness, Verdict
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.provenance import create_operation_provenance
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.journal import Journal


def report(repository: Path, action: OperationAction, verdict: Verdict, operation_id: str) -> OperationReport:
    identity = RepositoryIdentity(name=repository.name, path=repository)
    return OperationReport(
        action=action,
        provenance=create_operation_provenance(identity, operation_id=operation_id),
        repository=identity,
        execution_status=ExecutionStatus.COMPLETED,
        repository_verdict=verdict,
        reason_code=(ReasonCode.DEPENDENCIES_UPDATED if verdict is Verdict.UPDATED else ReasonCode.READY),
    )


def test_journal_retains_history_and_derives_current_freshness(tmp_path: Path) -> None:
    repository = tmp_path / "api"
    repository.mkdir()
    journal = Journal(LocalDatabase(tmp_path / "state.db"))

    first_init = report(repository, OperationAction.INIT, Verdict.READY, "init-1")
    update = report(repository, OperationAction.UPDATE, Verdict.UPDATED, "update-1")
    second_init = report(repository, OperationAction.INIT, Verdict.READY, "init-2")

    journal.commit_operation(first_init)
    current_init = journal.current(repository, OperationAction.INIT)
    assert current_init is not None
    assert current_init.report.provenance.operation_id == "init-1"
    assert current_init.freshness is ResultFreshness.CURRENT

    journal.commit_operation(update)
    current_init = journal.current(repository, OperationAction.INIT)
    current_update = journal.current(repository, OperationAction.UPDATE)
    assert current_init is not None and current_init.freshness is ResultFreshness.STALE
    assert current_update is not None and current_update.freshness is ResultFreshness.CURRENT

    journal.commit_operation(second_init)
    current_init = journal.current(repository, OperationAction.INIT)
    current_update = journal.current(repository, OperationAction.UPDATE)
    assert current_init is not None and current_init.report.provenance.operation_id == "init-2"
    assert current_init.freshness is ResultFreshness.CURRENT
    assert current_update is not None and current_update.freshness is ResultFreshness.STALE
    assert [item.provenance.operation_id for item in journal.history(repository)] == [
        "init-1",
        "update-1",
        "init-2",
    ]
    assert journal.operation("init-1") == first_init
