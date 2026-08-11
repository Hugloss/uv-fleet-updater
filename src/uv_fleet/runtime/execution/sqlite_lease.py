from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import TypeVar
from uuid import uuid4

from uv_fleet.core.errors import ExecutionBusy, OwnershipLost
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.execution.lease_contract import ExecutionKind, ExecutionLease, ExecutionTransaction, LeasePolicy, LeaseRow
from uv_fleet.runtime.execution.lease_environment import LeaseEnvironment, SystemLeaseEnvironment
from uv_fleet.runtime.durable_revision import require_durable_revision

DEFAULT_LEASE_POLICY = LeasePolicy()
T = TypeVar("T")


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

    def acquire_direct(self, *, expected_durable_revision: int) -> ExecutionLease:
        lease = self._new_lease("DIRECT", None)
        with self._database.transaction(write=True) as connection:
            require_durable_revision(connection, expected_durable_revision)
            self._insert_lease(connection, lease)
        return lease

    def acquire_fleet_with(
        self,
        fleet_run_id: str,
        *,
        expected_durable_revision: int,
        mutate: Callable[[ExecutionTransaction], T],
    ) -> tuple[ExecutionLease, T]:
        lease = self._new_lease("FLEET", fleet_run_id)
        with self._database.transaction(write=True) as connection:
            require_durable_revision(connection, expected_durable_revision)
            self._insert_lease(connection, lease)
            result = mutate(connection)
        return lease, result

    def heartbeat(self, lease: ExecutionLease) -> None:
        with self._database.transaction(write=True, revisioned=False) as connection:
            row = self._active_lease_row(connection, remove_expired=False)
            if row is None or str(row["lease_token"]) != lease.token:
                raise OwnershipLost("Execution lease was lost or expired")
            connection.execute(
                "UPDATE execution_lease SET heartbeat_at = ? WHERE singleton = 1",
                (self._environment.now().isoformat(),),
            )

    def release(self, lease: ExecutionLease) -> None:
        with self._database.transaction(write=True) as connection:
            connection.execute(
                "DELETE FROM execution_lease WHERE singleton = 1 AND lease_token = ?",
                (lease.token,),
            )

    def has_active_fleet(self, fleet_run_id: str) -> bool:
        with self._database.transaction() as connection:
            row = self._active_lease_row(connection, remove_expired=False)
            return (
                row is not None
                and str(row["kind"]) == "FLEET"
                and row["fleet_run_id"] == fleet_run_id
            )

    def active_lease(self) -> ExecutionLease | None:
        with self._database.transaction() as connection:
            return self.active_lease_in(connection)

    def active_lease_in(self, connection: ExecutionTransaction) -> ExecutionLease | None:
        """Read the live lease inside a caller-owned durable cut without opening another transaction."""
        row = self._active_lease_row(connection, remove_expired=False)
        if row is None:
            return None
        kind = str(row["kind"])
        return ExecutionLease(
            token=str(row["lease_token"]),
            kind="FLEET" if kind == "FLEET" else "DIRECT",
            fleet_run_id=str(row["fleet_run_id"]) if row["fleet_run_id"] is not None else None,
        )

    def request_cancel_with(
        self,
        fleet_run_id: str,
        mutate: Callable[[ExecutionTransaction], T],
    ) -> T:
        """Atomically persist the execution cancel flag and its durable domain fact."""
        with self._database.transaction(write=True) as connection:
            row = self._active_lease_row(connection, remove_expired=True)
            if row is None or str(row["kind"]) != "FLEET" or row["fleet_run_id"] != fleet_run_id:
                raise OwnershipLost("Fleet run no longer owns an execution lease")
            result = mutate(connection)
            connection.execute(
                "UPDATE execution_lease SET cancel_requested_at = ? WHERE singleton = 1",
                (self._environment.now().isoformat(),),
            )
            return result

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

    def _new_lease(self, kind: ExecutionKind, fleet_run_id: str | None) -> ExecutionLease:
        return ExecutionLease(token=f"lease-{uuid4().hex}", kind=kind, fleet_run_id=fleet_run_id)

    def _insert_lease(self, connection: ExecutionTransaction, lease: ExecutionLease) -> None:
        row = self._active_lease_row(connection, remove_expired=True)
        if row is not None:
            owner = str(row["kind"]).lower()
            run = row["fleet_run_id"]
            suffix = f" {run}" if run else ""
            raise ExecutionBusy(f"{owner.capitalize()} execution{suffix} is already active")
        now = self._environment.now().isoformat()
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
                lease.kind,
                lease.fleet_run_id,
                now,
                now,
            ),
        )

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
