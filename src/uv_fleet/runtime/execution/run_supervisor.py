from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from enum import StrEnum
from threading import Lock

from uv_fleet.core.errors import ExecutionBusy, RuntimeQuiescing


class RunTaskStatus(StrEnum):
    CREATED = "CREATED"
    RUNNING = "RUNNING"
    FINISHED = "FINISHED"


class RunSupervisorState(StrEnum):
    ACCEPTING = "ACCEPTING"
    QUIESCING = "QUIESCING"
    CLOSED = "CLOSED"


@dataclass(frozen=True, slots=True)
class RunTaskSnapshot:
    fleet_run_id: str
    status: RunTaskStatus
    failed: bool


@dataclass(slots=True)
class _RunTask:
    fleet_run_id: str
    status: RunTaskStatus = RunTaskStatus.CREATED
    future: Future[None] | None = None
    failed: bool = False


class RunExecutionSupervisor:
    """Own background FleetRun tasks and a one-way accepting→quiescing→closed lifecycle."""

    def __init__(self, *, max_active_runs: int = 1) -> None:
        self._pool = ThreadPoolExecutor(
            max_workers=max_active_runs,
            thread_name_prefix="uv-fleet-run",
        )
        self._tasks: dict[str, _RunTask] = {}
        self._lock = Lock()
        self._state = RunSupervisorState.ACCEPTING

    @property
    def state(self) -> RunSupervisorState:
        with self._lock:
            return self._state

    def submit(self, fleet_run_id: str, work: Callable[[], None]) -> None:
        with self._lock:
            if self._state is not RunSupervisorState.ACCEPTING:
                raise RuntimeQuiescing("Runtime is quiescing and cannot admit new FleetRun work")
            existing = self._tasks.get(fleet_run_id)
            if existing is not None and existing.status is not RunTaskStatus.FINISHED:
                raise ExecutionBusy(f"Fleet run is already submitted: {fleet_run_id}")
            task = _RunTask(fleet_run_id=fleet_run_id)
            self._tasks[fleet_run_id] = task
            task.future = self._pool.submit(self._run, task, work)

    def quiesce(self) -> None:
        with self._lock:
            if self._state is RunSupervisorState.ACCEPTING:
                self._state = RunSupervisorState.QUIESCING

    def snapshot(self, fleet_run_id: str) -> RunTaskSnapshot | None:
        with self._lock:
            task = self._tasks.get(fleet_run_id)
            if task is None:
                return None
            return RunTaskSnapshot(task.fleet_run_id, task.status, task.failed)

    def shutdown(self, *, wait: bool = True) -> None:
        self.quiesce()
        with self._lock:
            if self._state is RunSupervisorState.CLOSED:
                return
        # Never cancel an admitted-but-not-yet-started task.  Its durable run/lease
        # must reach the worker so cancellation/terminalization can cleanly finish.
        self._pool.shutdown(wait=wait, cancel_futures=False)
        with self._lock:
            self._state = RunSupervisorState.CLOSED

    def _run(self, task: _RunTask, work: Callable[[], None]) -> None:
        with self._lock:
            task.status = RunTaskStatus.RUNNING
        failed = False
        try:
            work()
        except BaseException:
            failed = True
            raise
        finally:
            with self._lock:
                task.failed = failed
                task.status = RunTaskStatus.FINISHED
