from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TypeVar
from threading import Event

from uv_fleet.core.errors import OwnershipLost
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.execution.lease_contract import ExecutionLease, ExecutionLeaseStore, ExecutionTransaction, LeasePolicy

T = TypeVar("T")
from uv_fleet.runtime.execution.lease_heartbeat import ExecutionLeaseHeartbeat
from uv_fleet.runtime.execution.sqlite_lease import DEFAULT_LEASE_POLICY, SQLiteExecutionLeaseStore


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

    def __init__(
        self,
        leases: ExecutionLeaseStore,
        *,
        heartbeat: ExecutionLeaseHeartbeat | None = None,
    ) -> None:
        self._leases = leases
        self._heartbeat = heartbeat or ExecutionLeaseHeartbeat(leases)

    @classmethod
    def for_database(
        cls,
        database: LocalDatabase,
        *,
        policy: LeasePolicy = DEFAULT_LEASE_POLICY,
    ) -> "ExecutionCoordinator":
        leases = SQLiteExecutionLeaseStore(database, policy=policy)
        return cls(
            leases,
            heartbeat=ExecutionLeaseHeartbeat(
                leases,
                interval_seconds=policy.heartbeat_interval_seconds,
            ),
        )

    def reserve_direct(self, *, expected_durable_revision: int) -> ExecutionTicket:
        return ExecutionTicket(
            self._leases.acquire_direct(expected_durable_revision=expected_durable_revision)
        )

    def reserve_fleet_with(
        self,
        fleet_run_id: str,
        *,
        expected_durable_revision: int,
        mutate: Callable[[ExecutionTransaction], T],
    ) -> tuple[ExecutionTicket, T]:
        lease, result = self._leases.acquire_fleet_with(
            fleet_run_id,
            expected_durable_revision=expected_durable_revision,
            mutate=mutate,
        )
        return ExecutionTicket(lease), result

    @contextmanager
    def activate(self, ticket: ExecutionTicket) -> Iterator[ExecutionSession]:
        lease = ticket._lease
        try:
            with self._heartbeat.monitor(lease) as lost:
                yield ExecutionSession(self._leases, lease, lost)
        finally:
            self._leases.release(lease)

    def abandon(self, ticket: ExecutionTicket) -> None:
        self._leases.release(ticket._lease)

    def request_cancel_with(
        self,
        fleet_run_id: str,
        mutate: Callable[[ExecutionTransaction], T],
    ) -> T:
        return self._leases.request_cancel_with(fleet_run_id, mutate)

    def has_active_fleet(self, fleet_run_id: str) -> bool:
        return self._leases.has_active_fleet(fleet_run_id)

    def active_lease(self) -> ExecutionLease | None:
        return self._leases.active_lease()

    def active_lease_in(self, transaction: ExecutionTransaction) -> ExecutionLease | None:
        return self._leases.active_lease_in(transaction)

    def assert_idle(self, connection: ExecutionTransaction) -> None:
        self._leases.assert_idle(connection)
