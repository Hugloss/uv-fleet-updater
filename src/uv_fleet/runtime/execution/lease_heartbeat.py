from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Event, Thread

from uv_fleet.runtime.execution.lease_contract import ExecutionLease, ExecutionLeaseStore


@dataclass(frozen=True, slots=True)
class ExecutionLeaseHeartbeat:
    """Own the managed worker that renews one already-acquired execution lease."""

    leases: ExecutionLeaseStore
    interval_seconds: float = 2.0

    @contextmanager
    def monitor(self, lease: ExecutionLease) -> Iterator[Event]:
        stop = Event()
        lost = Event()

        def beat() -> None:
            while not stop.wait(self.interval_seconds):
                try:
                    self.leases.heartbeat(lease)
                except Exception:
                    # A failed renewal means execution is unsafe until a fresh ownership
                    # assertion succeeds; callers therefore treat the session as lost.
                    lost.set()
                    stop.set()

        thread = Thread(
            target=beat,
            name=f"uv-fleet-lease-{lease.kind.lower()}",
            daemon=False,
        )
        thread.start()
        try:
            yield lost
        finally:
            stop.set()
            thread.join(timeout=self.interval_seconds + 1.0)
