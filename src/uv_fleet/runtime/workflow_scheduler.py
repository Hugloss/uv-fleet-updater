from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass

from uv_fleet.core.models.background import BackgroundFailure
from uv_fleet.core.vocabulary import BackgroundFailureStage


@dataclass(frozen=True, slots=True)
class WorkflowSchedulerSnapshot:
    running: bool
    ticks: int
    failures: int
    last_failure: BackgroundFailure | None


class WorkflowScheduler:
    """Own the process-local periodic worker; workflow semantics stay in services."""

    def __init__(
        self,
        tick: Callable[[set[str]], None],
        *,
        interval_seconds: float = 5.0,
    ) -> None:
        self._tick = tick
        self._interval = interval_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._startup_seen: set[str] = set()
        self._lock = threading.Lock()
        self._ticks = 0
        self._failures = 0
        self._last_failure: BackgroundFailure | None = None

    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            thread = threading.Thread(
                target=self._loop,
                name="uv-fleet-workflows",
                daemon=False,
            )
            self._thread = thread
            thread.start()

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            thread = self._thread
        if thread is not None:
            thread.join(timeout=max(1.0, self._interval * 2))
        with self._lock:
            if self._thread is thread and (thread is None or not thread.is_alive()):
                self._thread = None

    def tick(self) -> None:
        self._run_tick()

    def snapshot(self) -> WorkflowSchedulerSnapshot:
        with self._lock:
            thread = self._thread
            return WorkflowSchedulerSnapshot(
                running=thread is not None and thread.is_alive(),
                ticks=self._ticks,
                failures=self._failures,
                last_failure=self._last_failure.model_copy(deep=True) if self._last_failure is not None else None,
            )

    def _loop(self) -> None:
        while not self._stop.wait(self._interval):
            self._run_tick()

    def _run_tick(self) -> None:
        try:
            self._tick(self._startup_seen)
        except Exception as exc:
            with self._lock:
                self._failures += 1
                self._last_failure = BackgroundFailure.from_exception(exc, stage=BackgroundFailureStage.WORKFLOW_SCHEDULER)
            return
        with self._lock:
            self._ticks += 1
            self._last_failure = None
