from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from threading import Event, Thread
from uuid import uuid4

from uv_fleet.core.errors import ExecutionBusy, OwnershipLost
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.execution.lease_contract import ExecutionKind, ExecutionLease, ExecutionTransaction, LeasePolicy, LeaseRow
from uv_fleet.runtime.execution.lease_environment import LeaseEnvironment, SystemLeaseEnvironment

DEFAULT_LEASE_POLICY = LeasePolicy()


class SQLiteExecutionLeaseStore:
    """SQLite lease adapter; coordinator code depends only on the lease-store contract."""

    def __init__(
        self,
        database: LocalDatabase,
        *,
        environment: LeaseEnvironment | None = None,
        policy: LeasePolicy = DEFAULT_LEASE_POLICY,
    ) -> None:
        self._database = database
        self._environment = environment or SystemLeaseEnvironment()
        self._policy = policy

    def acquire_direct(self) -> ExecutionLease:
        return self._acquire("DIRECT", None)

    def acquire_fleet(self, fleet_run_id: str) -> ExecutionLease:
        return self._acquire("FLEET", fleet_run_id)

    def heartbeat(self, lease: ExecutionLease) -> None:
        with self._database.transaction(write=True, revisioned=False) as connection:
            row = self._active_lease_row(connection, remove_expired=True)
            if row is None or str(row["lease_token"]) != lease.token:
                raise OwnershipLost("Execution lease was lost or expired")
            connection.execute(
                "UPDATE execution_lease SET heartbeat_at = ? WHERE singleton = 1",
                (self._environment.now().isoformat(),),
            )

    def release(self, lease: ExecutionLease) -> None:
        with self._database.transaction(write=True, revisioned=False) as connection:
            connection.execute(
                "DELETE FROM execution_lease WHERE singleton = 1 AND lease_token = ?",
                (lease.token,),
            )

    def has_active_fleet(self, fleet_run_id: str) -> bool:
        with self._database.transaction(write=True, revisioned=False) as connection:
            row = self._active_lease_row(connection, remove_expired=True)
            return (
                row is not None
                and str(row["kind"]) == "FLEET"
                and row["fleet_run_id"] == fleet_run_id
            )

    def request_cancel(self, fleet_run_id: str) -> None:
        with self._database.transaction(write=True, revisioned=False) as connection:
            row = self._active_lease_row(connection, remove_expired=True)
            if row is None or str(row["kind"]) != "FLEET" or row["fleet_run_id"] != fleet_run_id:
                raise OwnershipLost("Fleet run no longer owns an execution lease")
            connection.execute(
                "UPDATE execution_lease SET cancel_requested_at = ? WHERE singleton = 1",
                (self._environment.now().isoformat(),),
            )

    def cancellation_requested(self, lease: ExecutionLease) -> bool:
        with self._database.transaction() as connection:
            row = self._active_lease_row(connection, remove_expired=False)
            if row is None or str(row["lease_token"]) != lease.token:
                raise OwnershipLost("Execution lease was lost or expired")
            return row["cancel_requested_at"] is not None

    def assert_owner(self, lease: ExecutionLease) -> None:
        with self._database.transaction() as connection:
            row = self._active_lease_row(connection, remove_expired=False)
            if row is None or str(row["lease_token"]) != lease.token:
                raise OwnershipLost("Execution lease was lost or expired")

    def assert_fleet_owner(self, lease: ExecutionLease, fleet_run_id: str) -> None:
        if lease.kind != "FLEET" or lease.fleet_run_id != fleet_run_id:
            raise OwnershipLost("Execution lease does not own this fleet run")
        self.assert_owner(lease)

    def assert_idle(self, connection: ExecutionTransaction) -> None:
        row = self._active_lease_row(connection, remove_expired=True)
        if row is None:
            return
        owner = str(row["kind"]).lower()
        run = row["fleet_run_id"]
        suffix = f" {run}" if run else ""
        raise ExecutionBusy(f"Cannot change fleet scope while {owner} execution{suffix} is active")

    @contextmanager
    def keep_alive(self, lease: ExecutionLease) -> Iterator[Event]:
        stop = Event()
        lost = Event()

        def beat() -> None:
            while not stop.wait(self._policy.heartbeat_interval_seconds):
                try:
                    self.heartbeat(lease)
                except Exception:
                    # Any heartbeat failure makes ownership unsafe until a fresh assertion succeeds.
                    lost.set()
                    stop.set()

        thread = Thread(target=beat, name=f"uv-fleet-lease-{lease.kind.lower()}", daemon=False)
        thread.start()
        try:
            yield lost
        finally:
            stop.set()
            thread.join(timeout=self._policy.heartbeat_interval_seconds + 1.0)

    def _acquire(self, kind: ExecutionKind, fleet_run_id: str | None) -> ExecutionLease:
        lease = ExecutionLease(token=f"lease-{uuid4().hex}", kind=kind, fleet_run_id=fleet_run_id)
        now = self._environment.now().isoformat()
        with self._database.transaction(write=True, revisioned=False) as connection:
            row = self._active_lease_row(connection, remove_expired=True)
            if row is not None:
                owner = str(row["kind"]).lower()
                run = row["fleet_run_id"]
                suffix = f" {run}" if run else ""
                raise ExecutionBusy(f"{owner.capitalize()} execution{suffix} is already active")
            connection.execute(
                """
                INSERT INTO execution_lease(
                    singleton, lease_token, owner_session_id, owner_pid, kind,
                    fleet_run_id, acquired_at, heartbeat_at
                ) VALUES (1, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    lease.token,
                    self._database.session_id,
                    self._environment.process_id(),
                    kind,
                    fleet_run_id,
                    now,
                    now,
                ),
            )
        return lease

    def _active_lease_row(
        self,
        connection: ExecutionTransaction,
        *,
        remove_expired: bool,
    ) -> LeaseRow | None:
        row = connection.execute("SELECT * FROM execution_lease WHERE singleton = 1").fetchone()
        if row is None:
            return None
        heartbeat = datetime.fromisoformat(str(row["heartbeat_at"]))
        owner_alive = self._environment.process_alive(int(row["owner_pid"]))
        if owner_alive and self._environment.now() - heartbeat <= self._policy.timeout:
            return row
        if remove_expired:
            connection.execute("DELETE FROM execution_lease WHERE singleton = 1")
        return None
