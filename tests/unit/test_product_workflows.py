from __future__ import annotations

import time
from pathlib import Path

import pytest

from uv_fleet.core.vocabulary import (
    DependencyKind,
    ExecutionStatus,
    OperationAction,
    Verdict,
)
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationExecution, OperationReport
from uv_fleet.core.models.provenance import create_operation_provenance
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import DependencyTarget
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.coordinator import ExecutionCoordinator
from uv_fleet.runtime.execution import ExecutionLeaseManager
from uv_fleet.runtime.state import LocalState
from uv_fleet.services.dependencies import DependencyCampaignService
from uv_fleet.services.discovery import DiscoveryService
from uv_fleet.services.fleet import FleetService
from uv_fleet.services.migration import MigrationService
from uv_fleet.services.operations import OperationService
from uv_fleet.services.repositories import RepositoryService
from uv_fleet.services.run_manager import FleetRunManager


class ProductRunner:
    def __init__(self, *, plan_failures: set[str] | None = None) -> None:
        self._plan_failures = plan_failures or set()

    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None = None,
        target: DependencyTarget | None = None,
        cancel_requested: object = None,
    ) -> OperationExecution:
        del cancel_requested
        identity = RepositoryIdentity(name=repository.name, path=repository)
        verdict = Verdict.READY
        reason = ReasonCode.READY
        if action is OperationAction.PLAN and repository.name in self._plan_failures:
            verdict = Verdict.FAILED
            reason = ReasonCode.TESTS_FAILED
        elif action is OperationAction.UPDATE:
            verdict = Verdict.UPDATED
            reason = ReasonCode.DEPENDENCIES_UPDATED
        elif action is OperationAction.PREPARE_REVIEW:
            verdict = Verdict.UPDATED
            reason = ReasonCode.REVIEW_PREPARED
        report = OperationReport(
            action=action,
            target=target,
            provenance=create_operation_provenance(identity, fleet_run_id=fleet_run_id),
            repository=identity,
            execution_status=ExecutionStatus.COMPLETED,
            repository_verdict=verdict,
            reason_code=reason,
        )
        return OperationExecution(
            returncode=0 if not verdict.needs_attention else 1,
            stdout="",
            stderr="",
            report=report,
        )


def make_repository(root: Path, name: str, *, direct: bool = True) -> Path:
    repository = root / name
    repository.mkdir(parents=True)
    dependency = 'dependencies=["httpx>=0.27"]\n' if direct else "dependencies=[]\n"
    (repository / "pyproject.toml").write_text(
        f'[project]\nname="{name}"\nversion="0.1.0"\n{dependency}',
        encoding="utf-8",
    )
    (repository / "uv.lock").write_text(
        'version = 1\n[[package]]\nname = "httpx"\nversion = "0.27.2"\n',
        encoding="utf-8",
    )
    (repository / ".git").mkdir()
    return repository


def make_services(
    tmp_path: Path,
    runner: ProductRunner,
) -> tuple[FleetService, FleetRunManager, DependencyCampaignService]:
    database = LocalDatabase(tmp_path / "state.db")
    state = LocalState(database)
    state.add_location(tmp_path / "repos")
    journal = state.journal
    leases = ExecutionLeaseManager(database)
    repositories = RepositoryService(state, DiscoveryService())
    operations = OperationService(runner, journal, ExecutionCoordinator(leases))
    fleet = FleetService(repositories, operations, state, MigrationService(state))
    manager = FleetRunManager(fleet, journal, ExecutionCoordinator(leases))
    campaigns = DependencyCampaignService(repositories, state)
    return fleet, manager, campaigns


def finish(
    manager: FleetRunManager,
    action: OperationAction,
    *,
    target: DependencyTarget | None = None,
    repository_ids: set[str] | None = None,
):
    started = manager.start(action, target=target, repository_ids=repository_ids)
    deadline = time.monotonic() + 3
    detail = manager.get(started.fleet_run_id)
    while not detail.run.status.terminal and time.monotonic() < deadline:
        time.sleep(0.01)
        detail = manager.get(started.fleet_run_id)
    assert detail.run.status.terminal
    return detail


def test_attention_groups_current_issues_and_issue_disappears_after_resolution(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    failed = make_repository(root, "api-failed")
    make_repository(root, "api-ready")
    fleet, manager, _ = make_services(tmp_path, ProductRunner(plan_failures={failed.name}))
    target = DependencyTarget(package="HTTP_X")
    assert target.package == "http-x"
    # Use the actual dependency target for the run; normalization itself is covered above.
    target = DependencyTarget(package="httpx")

    finish(manager, OperationAction.INIT)
    finish(manager, OperationAction.PLAN, target=target)
    snapshot = fleet.snapshot()

    assert snapshot.attention.action_required == 1
    assert snapshot.attention.healthy == 1
    assert len(snapshot.attention.groups) == 1
    group = snapshot.attention.groups[0]
    assert group.reason_code is ReasonCode.TESTS_FAILED
    assert [item.repository.name for item in group.repositories] == ["api-failed"]

    failed_id = next(
        repository.repository.repository_id
        for repository in snapshot.repositories
        if repository.repository.name == "api-failed"
    )
    finish(manager, OperationAction.INIT, repository_ids={failed_id})
    resolved = fleet.snapshot()

    assert resolved.attention.action_required == 0
    assert resolved.attention.healthy == 2
    assert resolved.attention.groups == []


def test_dependency_campaign_requires_current_successful_targeted_plan(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    make_repository(root, "direct", direct=True)
    make_repository(root, "transitive", direct=False)
    fleet, manager, campaigns = make_services(
        tmp_path,
        ProductRunner(plan_failures={"transitive"}),
    )
    target = DependencyTarget(package="HTTPX")

    finish(manager, OperationAction.INIT)
    before_plan = campaigns.preview("httpx")
    assert before_plan.affected == 2
    assert before_plan.ready == 2
    assert before_plan.safe_for_update == 0
    assert {row.dependency_kind for row in before_plan.repositories} == {
        DependencyKind.DIRECT,
        DependencyKind.TRANSITIVE,
    }
    assert all(row.model_dump()["safe_for_update"] is False for row in before_plan.repositories)

    plan = finish(manager, OperationAction.PLAN, target=target)
    assert plan.run.target == target
    assert all(report.target == target for report in plan.operations)

    preview = campaigns.preview("httpx")
    assert preview.safe_for_update == 1
    safe = [row for row in preview.repositories if row.safe_for_update]
    assert [row.repository.name for row in safe] == ["direct"]
    assert preview.model_dump(mode="json")["repositories"][0]["safe_for_update"] in {True, False}

    direct_id = next(row.repository.repository_id for row in preview.repositories if row.safe_for_update)
    update = finish(
        manager,
        OperationAction.UPDATE,
        target=target,
        repository_ids={direct_id},
    )
    assert [report.repository.name for report in update.operations] == ["direct"]
    assert update.operations[0].target == target


def test_review_preparation_is_derived_from_verified_update_and_disappears_after_commit(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    make_repository(root, "api-a")
    make_repository(root, "api-b")
    fleet, manager, _ = make_services(tmp_path, ProductRunner())
    target = DependencyTarget(package="httpx")

    finish(manager, OperationAction.INIT)
    finish(manager, OperationAction.PLAN, target=target)
    update = finish(manager, OperationAction.UPDATE, target=target)
    snapshot = fleet.snapshot()

    assert snapshot.attention.action_required == 0
    assert all(
        repository.guidance.reason_code is ReasonCode.DEPENDENCIES_UPDATED
        for repository in snapshot.repositories
    )
    assert snapshot.review_preparation is not None
    assert snapshot.review_preparation.update_fleet_run_id == update.run.fleet_run_id
    assert snapshot.review_preparation.target == target
    review_ids = {
        repository.repository_id for repository in snapshot.review_preparation.repositories
    }
    assert len(review_ids) == 2

    prepared = finish(
        manager,
        OperationAction.PREPARE_REVIEW,
        target=target,
        repository_ids=review_ids,
    )
    assert all(report.reason_code is ReasonCode.REVIEW_PREPARED for report in prepared.operations)
    assert all(report.target == target for report in prepared.operations)
    assert fleet.snapshot().review_preparation is None


def test_review_preparation_disappears_when_exact_update_is_invalidated(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    make_repository(root, "api-a")
    fleet, manager, _ = make_services(tmp_path, ProductRunner())
    target = DependencyTarget(package="httpx")

    finish(manager, OperationAction.INIT)
    finish(manager, OperationAction.PLAN, target=target)
    finish(manager, OperationAction.UPDATE, target=target)
    snapshot = fleet.snapshot()

    assert snapshot.review_preparation is not None
    repository_id = snapshot.repositories[0].repository.repository_id

    # A later Init invalidates the exact Update result that made the repository reviewable.
    finish(manager, OperationAction.INIT, repository_ids={repository_id})
    invalidated = fleet.snapshot()

    assert invalidated.review_preparation is None
    with pytest.raises(ValueError, match="verified dependency changes ready for review"):
        manager.start(
            OperationAction.PREPARE_REVIEW,
            target=target,
            repository_ids={repository_id},
        )
