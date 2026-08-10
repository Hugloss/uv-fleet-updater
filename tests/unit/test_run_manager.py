from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

import pytest

from uv_fleet.core.vocabulary import ExecutionStatus, FleetRunEventType, OperationAction, Verdict
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationExecution, OperationReport
from uv_fleet.core.models.provenance import create_operation_provenance
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.run import FleetRunStatus
from uv_fleet.core.ports.operation_runner import OperationCancelledError
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.coordinator import ExecutionCoordinator
from uv_fleet.runtime.execution import ExecutionLeaseManager
from uv_fleet.runtime.state import LocalState
from uv_fleet.services.discovery import DiscoveryService
from uv_fleet.services.fleet import FleetService
from uv_fleet.services.migration import MigrationService
from uv_fleet.services.operations import OperationService
from uv_fleet.services.repositories import RepositoryService
from uv_fleet.services.run_manager import FleetRunManager


class SlowReadyRunner:
    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None = None,
        cancel_requested: object = None,
    ) -> OperationExecution:
        time.sleep(0.05)
        identity = RepositoryIdentity(name=repository.name, path=repository)
        report = OperationReport(
            action=action,
            provenance=create_operation_provenance(identity, fleet_run_id=fleet_run_id),
            repository=identity,
            execution_status=ExecutionStatus.COMPLETED,
            repository_verdict=Verdict.READY,
            reason_code=ReasonCode.READY,
        )
        return OperationExecution(returncode=0, stdout="", stderr="", report=report)


class PartiallyFailingRunner:
    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None = None,
        cancel_requested: object = None,
    ) -> OperationExecution:
        if repository.name == "a":
            raise RuntimeError("intentional failure")
        identity = RepositoryIdentity(name=repository.name, path=repository)
        report = OperationReport(
            action=action,
            provenance=create_operation_provenance(identity, fleet_run_id=fleet_run_id),
            repository=identity,
            execution_status=ExecutionStatus.COMPLETED,
            repository_verdict=Verdict.READY,
            reason_code=ReasonCode.READY,
        )
        return OperationExecution(returncode=0, stdout="", stderr="", report=report)


class CancellableRunner:
    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None = None,
        cancel_requested: Callable[[], bool] | None = None,
    ) -> OperationExecution:
        assert cancel_requested is not None
        deadline = time.monotonic() + 3
        while not cancel_requested() and time.monotonic() < deadline:
            time.sleep(0.01)
        if cancel_requested():
            raise OperationCancelledError("cancelled")
        raise RuntimeError("cancellation was never observed")


def make_repository(root: Path, name: str) -> None:
    repository = root / name
    repository.mkdir(parents=True)
    (repository / "pyproject.toml").write_text("[project]\nname='x'\nversion='0.1.0'\n")
    (repository / ".git").mkdir()


def test_manager_owns_one_async_fleet_run_and_returns_journal_detail(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    make_repository(root, "a")
    make_repository(root, "b")
    database = LocalDatabase(tmp_path / "state.db")
    state = LocalState(database)
    state.add_location(root)
    journal = state.journal
    leases = ExecutionLeaseManager(database)
    repositories = RepositoryService(state, DiscoveryService())
    fleet = FleetService(repositories, OperationService(SlowReadyRunner(), journal, ExecutionCoordinator(leases)), state, MigrationService(state))
    manager = FleetRunManager(fleet, journal, ExecutionCoordinator(leases))

    started = manager.start(OperationAction.INIT)
    with pytest.raises(ValueError, match="already"):
        manager.start(OperationAction.INIT)

    deadline = time.monotonic() + 3
    detail = manager.get(started.fleet_run_id)
    while not detail.run.status.terminal and time.monotonic() < deadline:
        time.sleep(0.02)
        detail = manager.get(started.fleet_run_id)

    assert detail.run.status is FleetRunStatus.COMPLETED
    assert detail.run.progress.completed == 2
    assert len(detail.operations) == 2
    assert fleet.snapshot().summary.ready_for_update == 2


def test_parallel_failure_retains_every_successful_journal_result_in_run_detail(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    make_repository(root, "a")
    make_repository(root, "b")
    database = LocalDatabase(tmp_path / "state.db")
    state = LocalState(database)
    state.add_location(root)
    journal = state.journal
    leases = ExecutionLeaseManager(database)
    repositories = RepositoryService(state, DiscoveryService())
    fleet = FleetService(repositories, OperationService(PartiallyFailingRunner(), journal, ExecutionCoordinator(leases)), state, MigrationService(state))
    manager = FleetRunManager(fleet, journal, ExecutionCoordinator(leases))

    started = manager.start(OperationAction.INIT)
    deadline = time.monotonic() + 3
    detail = manager.get(started.fleet_run_id)
    while not detail.run.status.terminal and time.monotonic() < deadline:
        time.sleep(0.02)
        detail = manager.get(started.fleet_run_id)

    assert detail.run.status is FleetRunStatus.FAILED
    assert detail.run.progress.completed == 1
    assert len(detail.operations) == 1
    assert detail.operations[0].repository.name == "b"
    assert detail.operations[0].provenance.fleet_run_id == started.fleet_run_id


def test_manager_cancels_running_fleet_and_releases_execution_lease(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    make_repository(root, "a")
    database = LocalDatabase(tmp_path / "state.db")
    state = LocalState(database)
    state.add_location(root)
    journal = state.journal
    leases = ExecutionLeaseManager(database)
    repositories = RepositoryService(state, DiscoveryService())
    fleet = FleetService(repositories, OperationService(CancellableRunner(), journal, ExecutionCoordinator(leases)), state, MigrationService(state))
    manager = FleetRunManager(fleet, journal, ExecutionCoordinator(leases))

    started = manager.start(OperationAction.INIT)
    deadline = time.monotonic() + 2
    detail = manager.get(started.fleet_run_id)
    while detail.run.status is FleetRunStatus.QUEUED and time.monotonic() < deadline:
        time.sleep(0.01)
        detail = manager.get(started.fleet_run_id)

    cancelling = manager.cancel(started.fleet_run_id)
    assert cancelling.status is FleetRunStatus.CANCELLING

    detail = manager.get(started.fleet_run_id)
    while not detail.run.status.terminal and time.monotonic() < deadline:
        time.sleep(0.01)
        detail = manager.get(started.fleet_run_id)

    assert detail.run.status is FleetRunStatus.CANCELLED
    assert manager.cancel(started.fleet_run_id).status is FleetRunStatus.CANCELLED
    assert detail.operations == []
    event_types = [event.event_type for event in manager.events(started.fleet_run_id).events]
    assert event_types[-2:] == [
        FleetRunEventType.RUN_CANCEL_REQUESTED,
        FleetRunEventType.RUN_CANCELLED,
    ]
    replacement = leases.acquire_direct()
    leases.release(replacement)
