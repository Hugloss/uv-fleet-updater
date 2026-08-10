from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import Event, Thread
from typing import Literal
from uuid import uuid4

from uv_fleet.runtime.database import LocalDatabase

LEASE_TIMEOUT = timedelta(seconds=10)
HEARTBEAT_INTERVAL_SECONDS = 2.0
ExecutionKind = Literal["DIRECT", "FLEET"]


class ExecutionBusyError(ValueError):
    pass


class ExecutionLeaseLostError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class ExecutionLease:
    token: str
    kind: ExecutionKind
    fleet_run_id: str | None


class SQLiteExecutionLeaseStore:
    """Cross-process execution admission backed by one renewable SQLite lease."""

    def __init__(self, database: LocalDatabase) -> None:
        self._database = database

    def acquire_direct(self) -> ExecutionLease:
        return self._acquire("DIRECT", None)

    def acquire_fleet(self, fleet_run_id: str) -> ExecutionLease:
        return self._acquire("FLEET", fleet_run_id)

    def heartbeat(self, lease: ExecutionLease) -> None:
        with self._database.transaction(write=True, revisioned=False) as connection:
            row = _active_lease_row(connection, remove_expired=True)
            if row is None or str(row["lease_token"]) != lease.token:
                raise ExecutionLeaseLostError("Execution lease was lost or expired")
            connection.execute(
                "UPDATE execution_lease SET heartbeat_at = ? WHERE singleton = 1",
                (_now().isoformat(),),
            )

    def release(self, lease: ExecutionLease) -> None:
        with self._database.transaction(write=True, revisioned=False) as connection:
            connection.execute(
                "DELETE FROM execution_lease WHERE singleton = 1 AND lease_token = ?",
                (lease.token,),
            )

    def has_active_fleet(self, fleet_run_id: str) -> bool:
        with self._database.transaction(write=True, revisioned=False) as connection:
            row = _active_lease_row(connection, remove_expired=True)
            return (
                row is not None
                and str(row["kind"]) == "FLEET"
                and row["fleet_run_id"] == fleet_run_id
            )

    def request_cancel(self, fleet_run_id: str) -> None:
        with self._database.transaction(write=True, revisioned=False) as connection:
            row = _active_lease_row(connection, remove_expired=True)
            if row is None or str(row["kind"]) != "FLEET" or row["fleet_run_id"] != fleet_run_id:
                raise ExecutionLeaseLostError("Fleet run no longer owns an execution lease")
            connection.execute(
                "UPDATE execution_lease SET cancel_requested_at = ? WHERE singleton = 1",
                (_now().isoformat(),),
            )

    def cancellation_requested(self, lease: ExecutionLease) -> bool:
        with self._database.transaction() as connection:
            row = _active_lease_row(connection, remove_expired=False)
            if row is None or str(row["lease_token"]) != lease.token:
                raise ExecutionLeaseLostError("Execution lease was lost or expired")
            return row["cancel_requested_at"] is not None

    def assert_owner(self, lease: ExecutionLease) -> None:
        with self._database.transaction() as connection:
            row = _active_lease_row(connection, remove_expired=False)
            if row is None or str(row["lease_token"]) != lease.token:
                raise ExecutionLeaseLostError("Execution lease was lost or expired")

    def assert_fleet_owner(self, lease: ExecutionLease, fleet_run_id: str) -> None:
        if lease.kind != "FLEET" or lease.fleet_run_id != fleet_run_id:
            raise ExecutionLeaseLostError("Execution lease does not own this fleet run")
        self.assert_owner(lease)

    @contextmanager
    def keep_alive(self, lease: ExecutionLease) -> Iterator[Event]:
        stop = Event()
        lost = Event()

        def beat() -> None:
            while not stop.wait(HEARTBEAT_INTERVAL_SECONDS):
                try:
                    self.heartbeat(lease)
                except Exception:
                    lost.set()
                    stop.set()

        thread = Thread(target=beat, name=f"uv-fleet-lease-{lease.kind.lower()}", daemon=True)
        thread.start()
        try:
            yield lost
        finally:
            stop.set()
            thread.join(timeout=HEARTBEAT_INTERVAL_SECONDS + 1.0)

    def _acquire(self, kind: ExecutionKind, fleet_run_id: str | None) -> ExecutionLease:
        lease = ExecutionLease(token=f"lease-{uuid4().hex}", kind=kind, fleet_run_id=fleet_run_id)
        now = _now().isoformat()
        with self._database.transaction(write=True, revisioned=False) as connection:
            row = _active_lease_row(connection, remove_expired=True)
            if row is not None:
                owner = str(row["kind"]).lower()
                run = row["fleet_run_id"]
                suffix = f" {run}" if run else ""
                raise ExecutionBusyError(f"{owner.capitalize()} execution{suffix} is already active")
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
                    os.getpid(),
                    kind,
                    fleet_run_id,
                    now,
                    now,
                ),
            )
        return lease


def require_execution_idle(connection: sqlite3.Connection) -> None:
    row = _active_lease_row(connection, remove_expired=True)
    if row is None:
        return
    owner = str(row["kind"]).lower()
    run = row["fleet_run_id"]
    suffix = f" {run}" if run else ""
    raise ExecutionBusyError(f"Cannot change fleet scope while {owner} execution{suffix} is active")


def _active_lease_row(
    connection: sqlite3.Connection,
    *,
    remove_expired: bool,
) -> sqlite3.Row | None:
    row = connection.execute("SELECT * FROM execution_lease WHERE singleton = 1").fetchone()
    if row is None:
        return None
    heartbeat = datetime.fromisoformat(str(row["heartbeat_at"]))
    owner_alive = _pid_alive(int(row["owner_pid"]))
    if owner_alive and _now() - heartbeat <= LEASE_TIMEOUT:
        return row
    if remove_expired:
        connection.execute("DELETE FROM execution_lease WHERE singleton = 1")
    return None


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _now() -> datetime:
    return datetime.now(UTC)
