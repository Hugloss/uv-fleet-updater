from __future__ import annotations

from pathlib import Path

import pytest

from uv_fleet.api import dependencies
from uv_fleet.application import ApplicationRuntime
from uv_fleet.core.errors import CapabilityUnavailable, ErrorKind, ExecutionBusy
from uv_fleet.core.models.run import FleetRunFailure
from uv_fleet.core.vocabulary import FleetRunFailureStage, OperationAction
from uv_fleet.integrations.campaigns import CampaignRunner
from uv_fleet.runtime.workflow_scheduler import WorkflowScheduler


def test_api_dependencies_share_one_application_runtime(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UV_FLEET_DB", str(tmp_path / "runtime.db"))
    dependencies.application.cache_clear()
    runtime = dependencies.application()
    try:
        assert dependencies.fleet_service() is runtime.fleet
        assert dependencies.run_manager() is runtime.runs
        assert dependencies.workflow_service() is runtime.workflows
        assert runtime.database.path == (tmp_path / "runtime.db").resolve()
    finally:
        runtime.shutdown(wait_for_runs=False)
        dependencies.application.cache_clear()


def test_application_runtime_background_lifecycle_is_explicit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UV_FLEET_DB", str(tmp_path / "runtime.db"))
    runtime = ApplicationRuntime.build()
    try:
        assert runtime.workflow_scheduler.snapshot().running is False
        runtime.start_background()
        assert runtime.workflow_scheduler.snapshot().running is True
    finally:
        runtime.shutdown(wait_for_runs=False)
    assert runtime.workflow_scheduler.snapshot().running is False


def test_fleet_run_failure_preserves_domain_semantics() -> None:
    failure = FleetRunFailure.from_exception(
        ExecutionBusy("another execution owns the lease"),
        stage=FleetRunFailureStage.SUBMISSION,
    )
    assert failure.code == "EXECUTION_BUSY"
    assert failure.kind is ErrorKind.CONFLICT
    assert failure.retryable is True
    assert failure.stage is FleetRunFailureStage.SUBMISSION


def test_fleet_run_failure_normalizes_unexpected_exception() -> None:
    failure = FleetRunFailure.from_exception(
        RuntimeError("boom"),
        stage=FleetRunFailureStage.EXECUTION,
    )
    assert failure.code == "UNEXPECTED_RUN_FAILURE"
    assert failure.kind is ErrorKind.INTERNAL
    assert failure.retryable is False
    assert failure.message == "boom"


def test_workflow_scheduler_records_failure_then_recovers() -> None:
    calls = 0

    def tick(_startup_seen: set[str]) -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("temporary scheduler failure")

    scheduler = WorkflowScheduler(tick, interval_seconds=60)
    scheduler.tick()
    failed = scheduler.snapshot()
    assert failed.ticks == 0
    assert failed.failures == 1
    assert failed.last_failure is not None
    assert failed.last_failure.code == "UNEXPECTED_BACKGROUND_FAILURE"
    assert failed.last_failure.message == "temporary scheduler failure"

    scheduler.tick()
    recovered = scheduler.snapshot()
    assert recovered.ticks == 1
    assert recovered.failures == 1
    assert recovered.last_failure is None


def test_workflow_scheduler_worker_is_managed_non_daemon() -> None:
    scheduler = WorkflowScheduler(lambda _seen: None, interval_seconds=60)
    scheduler.start()
    try:
        assert scheduler._thread is not None  # unit-level lifecycle assertion
        assert scheduler._thread.daemon is False
    finally:
        scheduler.stop()
    assert scheduler.snapshot().running is False


def test_campaign_dispatcher_uses_typed_failure_for_invalid_target(tmp_path: Path) -> None:
    with pytest.raises(CapabilityUnavailable):
        CampaignRunner().run(
            tmp_path,
            OperationAction.PLAN,
            fleet_run_id=None,
            target=None,
            cancel_requested=None,
        )


def test_state_free_developer_cli_does_not_build_application_runtime(monkeypatch: pytest.MonkeyPatch) -> None:
    from uv_fleet import cli

    monkeypatch.setattr(
        cli.ApplicationRuntime,
        "build",
        staticmethod(lambda: pytest.fail("state-free developer command opened application runtime")),
    )
    assert cli.main(["dev", "architecture", "list"]) == 0
