from __future__ import annotations

import time
from pathlib import Path

from uv_fleet.core.vocabulary import (
    ExecutionStatus,
    FleetRunOutcome,
    FleetScope,
    OperationAction,
    ReadinessState,
    Verdict,
)
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationExecution, OperationReport
from uv_fleet.core.models.provenance import create_operation_provenance
from uv_fleet.core.models.repository import RepositoryIdentity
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


class ReadyRunner:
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


class PlanFailureRunner(ReadyRunner):
    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None = None,
        cancel_requested: object = None,
    ) -> OperationExecution:
        if action is not OperationAction.PLAN:
            return super().run(repository, action, fleet_run_id=fleet_run_id)
        identity = RepositoryIdentity(name=repository.name, path=repository)
        report = OperationReport(
            action=action,
            provenance=create_operation_provenance(identity, fleet_run_id=fleet_run_id),
            repository=identity,
            execution_status=ExecutionStatus.COMPLETED,
            repository_verdict=Verdict.FAILED,
            reason_code=ReasonCode.TESTS_FAILED,
        )
        return OperationExecution(returncode=1, stdout="", stderr="tests failed", report=report)


class SequenceRunner:
    def __init__(self) -> None:
        self.update_calls = 0

    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None = None,
        cancel_requested: object = None,
    ) -> OperationExecution:
        if action is OperationAction.INIT:
            verdict = Verdict.READY
        elif action is OperationAction.UPDATE:
            self.update_calls += 1
            verdict = Verdict.UPDATED if self.update_calls != 2 else Verdict.UNCHANGED
        else:
            verdict = Verdict.READY
        identity = RepositoryIdentity(name=repository.name, path=repository)
        report = OperationReport(
            action=action,
            provenance=create_operation_provenance(identity, fleet_run_id=fleet_run_id),
            repository=identity,
            execution_status=ExecutionStatus.COMPLETED,
            repository_verdict=verdict,
            reason_code=(
                ReasonCode.DEPENDENCIES_UPDATED
                if verdict is Verdict.UPDATED
                else ReasonCode.NO_UPDATES
                if verdict is Verdict.UNCHANGED
                else ReasonCode.READY
            ),
        )
        return OperationExecution(returncode=0, stdout="", stderr="", report=report)


def make_repository(root: Path, name: str) -> Path:
    repository = root / name
    repository.mkdir(parents=True)
    (repository / "pyproject.toml").write_text("[project]\nname='x'\nversion='0.1.0'\n")
    (repository / ".git").mkdir()
    return repository


def make_fleet(tmp_path: Path, runner: object) -> tuple[FleetService, FleetRunManager, OperationService]:
    root = tmp_path / "repos"
    root.mkdir(exist_ok=True)
    database = LocalDatabase(tmp_path / "state.db")
    state = LocalState(database)
    state.add_location(root)
    journal = state.journal
    leases = ExecutionLeaseManager(database)
    repositories = RepositoryService(state, DiscoveryService())
    operations = OperationService(runner, journal, ExecutionCoordinator(leases))  # type: ignore[arg-type]
    fleet = FleetService(repositories, operations, state, MigrationService(state))
    return fleet, FleetRunManager(fleet, journal, ExecutionCoordinator(leases)), operations


def finish(manager: FleetRunManager, action: OperationAction):
    started = manager.start(action)
    deadline = time.monotonic() + 3
    detail = manager.get(started.fleet_run_id)
    while not detail.run.status.terminal and time.monotonic() < deadline:
        time.sleep(0.01)
        detail = manager.get(started.fleet_run_id)
    assert detail.run.status.terminal
    return detail


def test_fleet_snapshot_uses_journal_as_operation_ssot(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    included = make_repository(root, "api")
    excluded = make_repository(root, "legacy")
    database = LocalDatabase(tmp_path / "state.db")
    state = LocalState(database)
    state.add_location(root)
    state.exclude(excluded, "Legacy")
    journal = state.journal
    leases = ExecutionLeaseManager(database)
    repositories = RepositoryService(state, DiscoveryService())
    fleet = FleetService(repositories, OperationService(ReadyRunner(), journal, ExecutionCoordinator(leases)), state, MigrationService(state))
    manager = FleetRunManager(fleet, journal, ExecutionCoordinator(leases))

    before = fleet.snapshot()
    repeated_before = fleet.snapshot()
    assert before.provenance.snapshot_id == repeated_before.provenance.snapshot_id
    assert before.summary.discovered == 2
    assert before.summary.not_checked == 1
    assert before.repositories[0].guidance.reason_code is ReasonCode.NOT_CHECKED

    detail = finish(manager, OperationAction.INIT)
    snapshot = fleet.snapshot()

    assert len(detail.operations) == 1
    assert detail.operations[0].repository.path == included.resolve()
    assert snapshot.summary.ready_for_update == 1
    assert snapshot.provenance.snapshot_id != before.provenance.snapshot_id
    source_ids = {source.operation_id for source in snapshot.provenance.source_operations}
    assert detail.operations[0].provenance.operation_id in source_ids
    legacy = next(repo for repo in snapshot.repositories if repo.scope is FleetScope.EXCLUDED)
    assert legacy.guidance.reason_code is ReasonCode.EXCLUDED


def test_plan_requires_current_ready_init(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    make_repository(root, "api")
    fleet, manager, _ = make_fleet(tmp_path, ReadyRunner())

    try:
        manager.start(OperationAction.PLAN)
    except ValueError as exc:
        assert "Run Initialize" in str(exc)
    else:
        raise AssertionError("plan must be gated until init is READY")

    finish(manager, OperationAction.INIT)
    detail = finish(manager, OperationAction.PLAN)
    assert len(detail.operations) == 1


def test_latest_fleet_update_summary_survives_newer_direct_update(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    repository = make_repository(root, "api")
    runner = SequenceRunner()
    fleet, manager, operations = make_fleet(tmp_path, runner)

    finish(manager, OperationAction.INIT)
    first_update = finish(manager, OperationAction.UPDATE)
    first_snapshot = fleet.snapshot()
    assert first_snapshot.summary.updated == 1
    assert first_snapshot.repositories[0].readiness_state is ReadinessState.STALE

    finish(manager, OperationAction.INIT)
    second_update = finish(manager, OperationAction.UPDATE)
    second_snapshot = fleet.snapshot()
    assert second_snapshot.summary.unchanged == 1
    latest_update = second_snapshot.latest_run(OperationAction.UPDATE)
    assert latest_update is not None
    assert latest_update.run.fleet_run_id == second_update.run.fleet_run_id

    direct = operations.run(repository, OperationAction.UPDATE)
    assert direct.report.provenance.fleet_run_id is None
    after_direct = fleet.snapshot()
    assert after_direct.repositories[0].update is not None
    assert after_direct.repositories[0].update.report.provenance.operation_id == direct.report.provenance.operation_id
    assert after_direct.summary.updated == 0
    assert after_direct.summary.unchanged == 1
    retained_update = after_direct.latest_run(OperationAction.UPDATE)
    assert retained_update is not None
    assert retained_update.run.fleet_run_id == second_update.run.fleet_run_id
    assert first_update.operations[0].provenance.operation_id != second_update.operations[0].provenance.operation_id


def test_failed_plan_remains_visible_in_snapshot_outcome_and_guidance(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    make_repository(root, "api")
    fleet, manager, _ = make_fleet(tmp_path, PlanFailureRunner())

    finish(manager, OperationAction.INIT)
    plan = finish(manager, OperationAction.PLAN)
    snapshot = fleet.snapshot()

    assert plan.outcome is FleetRunOutcome.ATTENTION_REQUIRED
    assert snapshot.summary.needs_attention == 1
    repository = snapshot.repositories[0]
    assert repository.plan is not None
    assert repository.plan.report.repository_verdict is Verdict.FAILED
    assert repository.guidance.reason_code is ReasonCode.TESTS_FAILED
    latest_plan = snapshot.latest_run(OperationAction.PLAN)
    assert latest_plan is not None
    assert latest_plan.outcome is FleetRunOutcome.ATTENTION_REQUIRED
