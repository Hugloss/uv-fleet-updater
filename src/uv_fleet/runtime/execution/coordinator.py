from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Event

from uv_fleet.core.errors import OwnershipLost
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.execution.lease_contract import ExecutionLease, ExecutionLeaseStore, ExecutionTransaction
from uv_fleet.runtime.execution.sqlite_lease import SQLiteExecutionLeaseStore


@dataclass(frozen=True, slots=True)
class ExecutionTicket:
    """Opaque admission token passed from request admission to the worker."""

    _lease: ExecutionLease


@dataclass(slots=True)
class ExecutionSession:
    """One live execution. Lease/heartbeat details stay private to runtime."""

    _leases: ExecutionLeaseStore
    _lease: ExecutionLease
    _lost: Event

    @property
    def fleet_run_id(self) -> str | None:
        return self._lease.fleet_run_id

    def cancel_requested(self) -> bool:
        if self._lost.is_set():
            return True
        try:
            return self._leases.cancellation_requested(self._lease)
        except OwnershipLost:
            return True

    def assert_owner(self) -> None:
        self._leases.assert_owner(self._lease)

    def assert_fleet_owner(self, fleet_run_id: str) -> None:
        self._leases.assert_fleet_owner(self._lease, fleet_run_id)


class ExecutionCoordinator:
    """Public runtime boundary for admission, heartbeat, cancellation and cleanup."""

    def __init__(self, leases: ExecutionLeaseStore) -> None:
        self._leases = leases

    @classmethod
    def for_database(cls, database: LocalDatabase) -> "ExecutionCoordinator":
        return cls(SQLiteExecutionLeaseStore(database))

    def reserve_direct(self) -> ExecutionTicket:
        return ExecutionTicket(self._leases.acquire_direct())

    def reserve_fleet(self, fleet_run_id: str) -> ExecutionTicket:
        return ExecutionTicket(self._leases.acquire_fleet(fleet_run_id))

    @contextmanager
    def activate(self, ticket: ExecutionTicket) -> Iterator[ExecutionSession]:
        lease = ticket._lease
        try:
            with self._leases.keep_alive(lease) as lost:
                yield ExecutionSession(self._leases, lease, lost)
        finally:
            self._leases.release(lease)

    def abandon(self, ticket: ExecutionTicket) -> None:
        self._leases.release(ticket._lease)

    def request_cancel(self, fleet_run_id: str) -> None:
        self._leases.request_cancel(fleet_run_id)

    def has_active_fleet(self, fleet_run_id: str) -> bool:
        return self._leases.has_active_fleet(fleet_run_id)

    def assert_idle(self, connection: ExecutionTransaction) -> None:
        self._leases.assert_idle(connection)
