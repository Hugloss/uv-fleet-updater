from pathlib import Path

from uv_fleet.core.models.enums import ExecutionStatus, OperationAction, Verdict
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.provenance import create_operation_provenance
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.state import LocalState
from uv_fleet.services.locations import LocationService


def test_location_change_does_not_destroy_operation_history(tmp_path: Path) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    identity = RepositoryIdentity(name="repo", path=repository)
    state = LocalState(LocalDatabase(tmp_path / "state.db"))
    journal = state.journal
    journal.commit_operation(
        OperationReport(
            action=OperationAction.INIT,
            provenance=create_operation_provenance(identity, operation_id="op-history"),
            repository=identity,
            execution_status=ExecutionStatus.COMPLETED,
            repository_verdict=Verdict.READY,
            reason_code=ReasonCode.READY,
        )
    )
    service = LocationService(state)

    service.add(tmp_path)

    assert journal.require_operation("op-history").repository == identity
