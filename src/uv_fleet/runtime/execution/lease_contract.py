from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import timedelta
from threading import Event
from typing import Literal, Protocol

ExecutionKind = Literal["DIRECT", "FLEET"]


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
    def acquire_direct(self) -> ExecutionLease: ...
    def acquire_fleet(self, fleet_run_id: str) -> ExecutionLease: ...
    def release(self, lease: ExecutionLease) -> None: ...
    def keep_alive(self, lease: ExecutionLease) -> AbstractContextManager[Event]: ...
    def cancellation_requested(self, lease: ExecutionLease) -> bool: ...
    def assert_owner(self, lease: ExecutionLease) -> None: ...
    def assert_fleet_owner(self, lease: ExecutionLease, fleet_run_id: str) -> None: ...
    def request_cancel(self, fleet_run_id: str) -> None: ...
    def has_active_fleet(self, fleet_run_id: str) -> bool: ...
    def assert_idle(self, transaction: ExecutionTransaction) -> None: ...
