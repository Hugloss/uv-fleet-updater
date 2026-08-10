from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from enum import StrEnum
from threading import Lock

from uv_fleet.core.errors import ExecutionBusy


class RunTaskStatus(StrEnum):
    CREATED = "CREATED"
    RUNNING = "RUNNING"
    FINISHED = "FINISHED"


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
    """Own the lifecycle of background fleet-run work inside this process."""

    def __init__(self, *, max_active_runs: int = 1) -> None:
        self._max_active_runs = max_active_runs
        self._pool = self._new_pool()
        self._tasks: dict[str, _RunTask] = {}
        self._lock = Lock()
        self._closed = False

    def submit(self, fleet_run_id: str, work: Callable[[], None]) -> None:
        with self._lock:
            if self._closed:
                self._pool = self._new_pool()
                self._closed = False
            existing = self._tasks.get(fleet_run_id)
            if existing is not None and existing.status is not RunTaskStatus.FINISHED:
                raise ExecutionBusy(f"Fleet run is already submitted: {fleet_run_id}")
            task = _RunTask(fleet_run_id=fleet_run_id)
            self._tasks[fleet_run_id] = task
            task.future = self._pool.submit(self._run, task, work)

    def snapshot(self, fleet_run_id: str) -> RunTaskSnapshot | None:
        with self._lock:
            task = self._tasks.get(fleet_run_id)
            if task is None:
                return None
            return RunTaskSnapshot(task.fleet_run_id, task.status, task.failed)

    def shutdown(self, *, wait: bool = False) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
        self._pool.shutdown(wait=wait, cancel_futures=True)

    def _new_pool(self) -> ThreadPoolExecutor:
        return ThreadPoolExecutor(
            max_workers=self._max_active_runs,
            thread_name_prefix="uv-fleet-run",
        )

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
