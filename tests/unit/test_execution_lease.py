from pathlib import Path

import pytest

from uv_fleet.runtime.durable_revision import read_durable_revision
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.core.errors import ExecutionBusy
from uv_fleet.runtime.execution.sqlite_lease import SQLiteExecutionLeaseStore
from uv_fleet.runtime.state import LocalState


def test_execution_lease_serializes_independent_process_sessions(tmp_path: Path) -> None:
    path = tmp_path / "state.db"
    first_database = LocalDatabase(path)
    second_database = LocalDatabase(path)
    first = SQLiteExecutionLeaseStore(first_database)
    second = SQLiteExecutionLeaseStore(second_database)

    direct = first.acquire_direct(expected_durable_revision=first_database.durable_revision())
    with pytest.raises(ExecutionBusy, match="Direct execution"):
        second.acquire_fleet_with(
            "fleet-2",
            expected_durable_revision=second_database.durable_revision(),
            mutate=lambda _connection: None,
        )

    first.release(direct)
    fleet, _ = second.acquire_fleet_with(
        "fleet-2",
        expected_durable_revision=second_database.durable_revision(),
        mutate=lambda _connection: None,
    )
    second.release(fleet)


def test_scope_mutation_is_blocked_by_direct_execution_lease(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    state = LocalState(database)
    leases = SQLiteExecutionLeaseStore(database)
    lease = leases.acquire_direct(expected_durable_revision=database.durable_revision())

    try:
        with pytest.raises(ExecutionBusy, match="Cannot change fleet scope"):
            state.add_location(tmp_path / "repos")
    finally:
        leases.release(lease)


def test_dead_owner_pid_allows_immediate_lease_recovery(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    leases = SQLiteExecutionLeaseStore(database)
    lease = leases.acquire_direct(expected_durable_revision=database.durable_revision())
    with database.transaction(write=True, revisioned=False) as connection:
        connection.execute(
            "UPDATE execution_lease SET owner_pid = ? WHERE singleton = 1",
            (999_999_999,),
        )

    replacement_database = LocalDatabase(database.path)
    replacement_store = SQLiteExecutionLeaseStore(replacement_database)
    replacement, _ = replacement_store.acquire_fleet_with(
        "fleet-recovered",
        expected_durable_revision=replacement_database.durable_revision(),
        mutate=lambda _connection: None,
    )
    assert replacement.fleet_run_id == "fleet-recovered"
    leases.release(lease)


def test_execution_lease_ownership_transitions_advance_durable_revision_but_heartbeat_does_not(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    leases = SQLiteExecutionLeaseStore(database)

    with database.transaction() as connection:
        before = read_durable_revision(connection)

    lease, _ = leases.acquire_fleet_with(
        "fleet-1",
        expected_durable_revision=before,
        mutate=lambda _connection: None,
    )
    after_acquire = database.durable_revision()
    assert after_acquire == before + 1
    assert leases.cancellation_requested(lease) is False
    leases.heartbeat(lease)
    assert database.durable_revision() == after_acquire
    leases.release(lease)

    with database.transaction() as connection:
        after = read_durable_revision(connection)

    assert after == before + 2


def test_expired_lease_recovery_is_deterministic_with_injected_clock(tmp_path: Path) -> None:
    from datetime import UTC, datetime, timedelta

    from uv_fleet.runtime.execution.lease_contract import LeasePolicy

    class FakeLeaseEnvironment:
        def __init__(self) -> None:
            self.current = datetime(2026, 8, 10, tzinfo=UTC)

        def now(self) -> datetime:
            return self.current

        def process_id(self) -> int:
            return 4242

        def process_alive(self, pid: int) -> bool:
            return pid == 4242

    database = LocalDatabase(tmp_path / "deterministic-lease.db")
    environment = FakeLeaseEnvironment()
    policy = LeasePolicy(timeout=timedelta(seconds=5), heartbeat_interval_seconds=1.0)
    first = SQLiteExecutionLeaseStore(database, environment=environment, policy=policy)
    abandoned = first.acquire_direct(expected_durable_revision=database.durable_revision())

    environment.current += timedelta(seconds=6)
    second_database = LocalDatabase(database.path)
    second = SQLiteExecutionLeaseStore(second_database, environment=environment, policy=policy)
    replacement, _ = second.acquire_fleet_with(
        "fleet-after-expiry",
        expected_durable_revision=second_database.durable_revision(),
        mutate=lambda _connection: None,
    )

    assert replacement.fleet_run_id == "fleet-after-expiry"
    second.release(replacement)
    first.release(abandoned)


def test_sqlite_lease_store_has_no_background_worker_lifecycle() -> None:
    from inspect import getsource

    source = getsource(SQLiteExecutionLeaseStore)
    assert "def keep_alive(" not in source
    assert "Thread(" not in source


def test_execution_lease_heartbeat_marks_failed_renewal_as_lost() -> None:
    from typing import cast

    from uv_fleet.runtime.execution.lease_contract import ExecutionLease, ExecutionLeaseStore
    from uv_fleet.runtime.execution.lease_heartbeat import ExecutionLeaseHeartbeat

    class FailingLeases:
        def heartbeat(self, lease: ExecutionLease) -> None:
            raise RuntimeError("renewal failed")

    lease = ExecutionLease(token="lease-token", kind="DIRECT", fleet_run_id=None)
    heartbeat = ExecutionLeaseHeartbeat(cast(ExecutionLeaseStore, FailingLeases()), interval_seconds=0.001)
    with heartbeat.monitor(lease) as lost:
        assert lost.wait(timeout=1.0)
