from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from collections.abc import Callable
from typing import Literal, Protocol, TypeVar

ExecutionKind = Literal["DIRECT", "FLEET"]
T = TypeVar("T")


class LeaseRow(Protocol):
    def __getitem__(self, key: str) -> object: ...


class LeaseCursor(Protocol):
    def fetchone(self) -> LeaseRow | None: ...


class ExecutionTransaction(Protocol):
    def execute(self, sql: str, parameters: tuple[object, ...] = ()) -> LeaseCursor: ...


@dataclass(frozen=True, slots=True)
class ExecutionLease:
    token: str
    kind: ExecutionKind
    fleet_run_id: str | None


@dataclass(frozen=True, slots=True)
class LeasePolicy:
    timeout: timedelta = timedelta(seconds=10)
    heartbeat_interval_seconds: float = 2.0


class ExecutionLeaseStore(Protocol):
    def acquire_direct(self, *, expected_durable_revision: int) -> ExecutionLease: ...
    def acquire_fleet_with(
        self, fleet_run_id: str, *, expected_durable_revision: int, mutate: Callable[[ExecutionTransaction], T]
    ) -> tuple[ExecutionLease, T]: ...
    def heartbeat(self, lease: ExecutionLease) -> None: ...
    def release(self, lease: ExecutionLease) -> None: ...
    def cancellation_requested(self, lease: ExecutionLease) -> bool: ...
    def assert_owner(self, lease: ExecutionLease) -> None: ...
    def assert_fleet_owner(self, lease: ExecutionLease, fleet_run_id: str) -> None: ...
    def request_cancel_with(
        self, fleet_run_id: str, mutate: Callable[[ExecutionTransaction], T]
    ) -> T: ...
    def has_active_fleet(self, fleet_run_id: str) -> bool: ...
    def active_lease(self) -> ExecutionLease | None: ...
    def active_lease_in(self, transaction: ExecutionTransaction) -> ExecutionLease | None: ...
    def assert_idle(self, transaction: ExecutionTransaction) -> None: ...
