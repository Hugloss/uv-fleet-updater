from pathlib import Path

import pytest

from uv_fleet.runtime.exclusions import read_state_revision
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.execution import ExecutionBusyError
from uv_fleet.runtime.execution.sqlite_lease import SQLiteExecutionLeaseStore
from uv_fleet.runtime.state import LocalState


def test_execution_lease_serializes_independent_process_sessions(tmp_path: Path) -> None:
    path = tmp_path / "state.db"
    first = SQLiteExecutionLeaseStore(LocalDatabase(path))
    second = SQLiteExecutionLeaseStore(LocalDatabase(path))

    direct = first.acquire_direct()
    with pytest.raises(ExecutionBusyError, match="Direct execution"):
        second.acquire_fleet("fleet-2")

    first.release(direct)
    fleet = second.acquire_fleet("fleet-2")
    second.release(fleet)


def test_scope_mutation_is_blocked_by_direct_execution_lease(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    state = LocalState(database)
    leases = SQLiteExecutionLeaseStore(database)
    lease = leases.acquire_direct()

    try:
        with pytest.raises(ExecutionBusyError, match="Cannot change fleet scope"):
            state.add_location(tmp_path / "repos")
    finally:
        leases.release(lease)


def test_dead_owner_pid_allows_immediate_lease_recovery(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    leases = SQLiteExecutionLeaseStore(database)
    lease = leases.acquire_direct()
    with database.transaction(write=True, revisioned=False) as connection:
        connection.execute(
            "UPDATE execution_lease SET owner_pid = ? WHERE singleton = 1",
            (999_999_999,),
        )

    replacement = SQLiteExecutionLeaseStore(LocalDatabase(database.path)).acquire_fleet("fleet-recovered")
    assert replacement.fleet_run_id == "fleet-recovered"
    leases.release(lease)


def test_execution_lease_coordination_does_not_advance_state_revision(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    leases = SQLiteExecutionLeaseStore(database)

    with database.transaction() as connection:
        before = read_state_revision(connection)

    lease = leases.acquire_fleet("fleet-1")
    SQLiteExecutionLeaseStore(LocalDatabase(database.path)).request_cancel("fleet-1")
    assert leases.cancellation_requested(lease)
    leases.heartbeat(lease)
    leases.release(lease)

    with database.transaction() as connection:
        after = read_state_revision(connection)

    assert after == before
