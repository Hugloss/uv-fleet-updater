from __future__ import annotations

from threading import Event

import pytest

from uv_fleet.core.errors import ExecutionBusy, RuntimeQuiescing
from uv_fleet.runtime.execution.run_supervisor import RunExecutionSupervisor, RunTaskStatus


def test_supervisor_tracks_owned_task_and_rejects_duplicate_submission() -> None:
    supervisor = RunExecutionSupervisor()
    entered = Event()
    release = Event()

    def work() -> None:
        entered.set()
        release.wait(timeout=2)

    supervisor.submit("run-1", work)
    assert entered.wait(timeout=2)
    snapshot = supervisor.snapshot("run-1")
    assert snapshot is not None and snapshot.status is RunTaskStatus.RUNNING

    with pytest.raises(ExecutionBusy, match="already submitted"):
        supervisor.submit("run-1", lambda: None)

    release.set()
    supervisor.shutdown(wait=True)
    snapshot = supervisor.snapshot("run-1")
    assert snapshot is not None and snapshot.status is RunTaskStatus.FINISHED
    assert snapshot.failed is False


def test_supervisor_closed_lifecycle_never_reopens() -> None:
    supervisor = RunExecutionSupervisor()
    supervisor.shutdown(wait=True)

    with pytest.raises(RuntimeQuiescing, match="quiescing"):
        supervisor.submit("run-after-restart", lambda: None)
