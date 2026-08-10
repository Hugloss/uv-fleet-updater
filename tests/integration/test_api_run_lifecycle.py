from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from fastapi.testclient import TestClient

from uv_fleet.api import dependencies
from uv_fleet.api.app import create_app
from uv_fleet.core.vocabulary import ExecutionStatus, OperationAction, Verdict
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationExecution, OperationReport
from uv_fleet.core.models.provenance import create_operation_provenance
from uv_fleet.core.models.repository import RepositoryIdentity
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


class ApiReadyRunner:
    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None = None,
        cancel_requested: object = None,
    ) -> OperationExecution:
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


class ApiCancellableRunner:
    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None = None,
        cancel_requested: Callable[[], bool] | None = None,
    ) -> OperationExecution:
        assert cancel_requested is not None
        deadline = time.monotonic() + 15
        while not cancel_requested() and time.monotonic() < deadline:
            time.sleep(0.01)
        raise OperationCancelledError("cancelled")


def test_async_run_api_returns_run_detail_from_session_journal(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    repository = root / "api"
    repository.mkdir(parents=True)
    (repository / ".git").mkdir()
    (repository / "pyproject.toml").write_text("[project]\nname='api'\nversion='0.1.0'\n")

    database = LocalDatabase(tmp_path / "state.db")
    state = LocalState(database)
    state.add_location(root)
    journal = state.journal
    leases = ExecutionLeaseManager(database)
    repositories = RepositoryService(state, DiscoveryService())
    fleet = FleetService(repositories, OperationService(ApiReadyRunner(), journal, ExecutionCoordinator(leases)), state, MigrationService(state))
    manager = FleetRunManager(fleet, journal, ExecutionCoordinator(leases))
    app = create_app()
    app.dependency_overrides[dependencies.fleet_service] = lambda: fleet
    app.dependency_overrides[dependencies.run_manager] = lambda: manager

    try:
        client = TestClient(app)
        started = client.post("/api/fleet/runs", json={"action": "init"})
        assert started.status_code == 202
        run_id = started.json()["fleet_run_id"]

        deadline = time.monotonic() + 2
        detail = client.get(f"/api/fleet/runs/{run_id}").json()
        while detail["run"]["status"] not in {"COMPLETED", "FAILED"} and time.monotonic() < deadline:
            time.sleep(0.01)
            detail = client.get(f"/api/fleet/runs/{run_id}").json()

        assert detail["run"]["status"] == "COMPLETED"
        assert detail["run"]["targets"][0]["name"] == "api"
        assert len(detail["operations"]) == 1
        operation_id = detail["operations"][0]["provenance"]["operation_id"]
        events = client.get(f"/api/fleet/runs/{run_id}/events").json()
        assert events["run"]["progress"]["completed"] == 1
        completed = next(event for event in events["events"] if event["event_type"] == "REPOSITORY_COMPLETED")
        assert completed["operation_id"] == operation_id
        assert "reason_code" not in completed
        snapshot = client.get("/api/fleet").json()
        assert snapshot["summary"]["ready_for_update"] == 1
        latest_init = next(
            detail for detail in snapshot["latest_fleet_runs"] if detail["run"]["action"] == "init"
        )
        assert latest_init["run"]["fleet_run_id"] == run_id
        assert latest_init["operations"][0]["provenance"]["operation_id"] == operation_id
        assert latest_init["outcome"] == "SUCCESS"
        assert snapshot["provenance"]["state_revision"] >= snapshot["provenance"]["journal_revision"] > 0
    finally:
        app.dependency_overrides.clear()


def test_cancel_api_moves_run_to_cancelled_terminal_state(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    repository = root / "api"
    repository.mkdir(parents=True)
    (repository / ".git").mkdir()
    (repository / "pyproject.toml").write_text("[project]\nname='api'\nversion='0.1.0'\n")

    database = LocalDatabase(tmp_path / "cancel.db")
    state = LocalState(database)
    state.add_location(root)
    journal = state.journal
    leases = ExecutionLeaseManager(database)
    repositories = RepositoryService(state, DiscoveryService())
    fleet = FleetService(repositories, OperationService(ApiCancellableRunner(), journal, ExecutionCoordinator(leases)), state, MigrationService(state))
    manager = FleetRunManager(fleet, journal, ExecutionCoordinator(leases))
    app = create_app()
    app.dependency_overrides[dependencies.fleet_service] = lambda: fleet
    app.dependency_overrides[dependencies.run_manager] = lambda: manager

    try:
        client = TestClient(app)
        started = client.post("/api/fleet/runs", json={"action": "init"})
        assert started.status_code == 202
        run_id = started.json()["fleet_run_id"]

        cancelled = client.post(f"/api/fleet/runs/{run_id}/cancel")
        assert cancelled.status_code == 202
        assert cancelled.json()["status"] in {"CANCELLING", "CANCELLED"}

        deadline = time.monotonic() + 2
        detail = client.get(f"/api/fleet/runs/{run_id}").json()
        while detail["run"]["status"] != "CANCELLED" and time.monotonic() < deadline:
            time.sleep(0.01)
            detail = client.get(f"/api/fleet/runs/{run_id}").json()

        assert detail["run"]["status"] == "CANCELLED"
        assert detail["outcome"] == "CANCELLED"
        repeated = client.post(f"/api/fleet/runs/{run_id}/cancel")
        assert repeated.status_code == 202
        assert repeated.json()["status"] == "CANCELLED"
        events = client.get(f"/api/fleet/runs/{run_id}/events").json()["events"]
        event_types = [event["event_type"] for event in events]
        assert "RUN_CANCEL_REQUESTED" in event_types
        assert event_types[-1] == "RUN_CANCELLED"
    finally:
        app.dependency_overrides.clear()


def test_run_history_api_lists_compact_durable_runs_and_supports_paging(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    repository = root / "api"
    repository.mkdir(parents=True)
    (repository / ".git").mkdir()
    (repository / "pyproject.toml").write_text("[project]\nname='api'\nversion='0.1.0'\n")

    database = LocalDatabase(tmp_path / "history-api.db")
    state = LocalState(database)
    state.add_location(root)
    journal = state.journal
    leases = ExecutionLeaseManager(database)
    repositories = RepositoryService(state, DiscoveryService())
    fleet = FleetService(repositories, OperationService(ApiReadyRunner(), journal, ExecutionCoordinator(leases)), state, MigrationService(state))
    manager = FleetRunManager(fleet, journal, ExecutionCoordinator(leases))
    app = create_app()
    app.dependency_overrides[dependencies.fleet_service] = lambda: fleet
    app.dependency_overrides[dependencies.run_manager] = lambda: manager

    try:
        client = TestClient(app)
        run_ids: list[str] = []
        for _ in range(2):
            started = client.post("/api/fleet/runs", json={"action": "init"})
            assert started.status_code == 202
            run_id = started.json()["fleet_run_id"]
            run_ids.append(run_id)
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline:
                detail = client.get(f"/api/fleet/runs/{run_id}").json()
                if detail["run"]["status"] == "COMPLETED":
                    break
                time.sleep(0.01)
            assert detail["run"]["status"] == "COMPLETED"

        first = client.get("/api/fleet/runs?limit=1")
        assert first.status_code == 200
        payload = first.json()
        assert payload["items"][0]["run"]["fleet_run_id"] == run_ids[-1]
        assert payload["items"][0]["outcome"] == "SUCCESS"
        assert "operations" not in payload["items"][0]
        cursor = payload["next_before_revision"]
        assert cursor is not None

        second = client.get(f"/api/fleet/runs?limit=1&before_revision={cursor}").json()
        assert second["items"][0]["run"]["fleet_run_id"] == run_ids[0]
        assert second["next_before_revision"] is None
    finally:
        app.dependency_overrides.clear()
