from __future__ import annotations

from tests.factories.runtime_safety import proven_runtime_safety
from tests.factories.runtime_stack import fleet_stack

import time
from pathlib import Path

from uv_fleet.core.capability_model import CapabilityPrerequisite, CapabilityRunnerKind, CapabilityTargetSelector
from uv_fleet.core.errors import CapabilityUnavailable
from uv_fleet.core.capability_registry import capability_for
from uv_fleet.core.vocabulary import (
    ExecutionStatus,
    OperationAction,
    PythonCampaignMode,
    ReadinessState,
    UvRecipeId,
    Verdict,
    WorkflowExecutionStatus,
    WorkflowHealthChange,
)
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationExecution, OperationReport
from uv_fleet.core.models.provenance import create_operation_provenance
from uv_fleet.core.models.recipe import UvRecipeResult
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import DependencyGroupTarget, OperationTarget, PythonTarget, UvRecipeTarget
from uv_fleet.core.models.workflow import WorkflowCreate, WorkflowStep
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.state import LocalState
from uv_fleet.runtime.workflow_definitions import WorkflowDefinitionStore
from uv_fleet.runtime.workflow_executions import WorkflowExecutionStore
from uv_fleet.services.workflow_execution import WorkflowExecutionEngine
from uv_fleet.services.campaigns import CampaignService
from uv_fleet.services.discovery import DiscoveryService
from uv_fleet.services.fleet import FleetService
from uv_fleet.services.migration import MigrationService
from uv_fleet.services.repositories import RepositoryService
from uv_fleet.services.run_manager import FleetRunManager
from uv_fleet.services.workflows import WorkflowService


class _RecipeRunner:
    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None = None,
        target: OperationTarget | None = None,
        cancel_requested: object = None,
    ) -> OperationExecution:
        del cancel_requested
        identity = RepositoryIdentity(name=repository.name, path=repository)
        assert action is OperationAction.RECIPE
        assert isinstance(target, UvRecipeTarget)
        report = OperationReport(
            action=action,
            target=target,
            provenance=create_operation_provenance(identity, fleet_run_id=fleet_run_id),
            repository=identity,
            execution_status=ExecutionStatus.COMPLETED,
            repository_verdict=Verdict.READY,
            reason_code=ReasonCode.READY,
            recipe=UvRecipeResult(
                recipe=target.recipe,
                safety=capability_for(action, target).safety,  # type: ignore[arg-type]
                argv=["uv", target.recipe.value.lower()],
                exit_code=0,
            ),
        )
        return OperationExecution(returncode=0, stdout="", stderr="", report=report)


def _repo(root: Path, name: str, pyproject: str) -> Path:
    repo = root / name
    repo.mkdir(parents=True)
    (repo / ".git").mkdir()
    (repo / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    (repo / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    return repo


def _ready(state: LocalState, repo: Path) -> None:
    identity = RepositoryIdentity(name=repo.name, path=repo)
    state.journal.commit_operation(
        OperationReport(
            action=OperationAction.INIT,
            provenance=create_operation_provenance(identity, fleet_run_id=None),
            repository=identity,
            execution_status=ExecutionStatus.COMPLETED,
            repository_verdict=Verdict.READY,
            reason_code=ReasonCode.READY,
        )
    )


def test_capability_registry_resolves_python_and_group_campaigns() -> None:
    python_plan = capability_for(OperationAction.PLAN, PythonTarget(version="3.13"))
    group_update = capability_for(OperationAction.UPDATE, DependencyGroupTarget(group="dev"))
    assert python_plan.runner_kind is CapabilityRunnerKind.CAMPAIGN
    assert python_plan.selector is CapabilityTargetSelector.PYTHON_PROJECT
    assert group_update.runner_kind is CapabilityRunnerKind.CAMPAIGN
    assert group_update.selector is CapabilityTargetSelector.DEPENDENCY_GROUP_USAGE
    assert CapabilityPrerequisite.CURRENT_PLAN in group_update.prerequisites


def test_python_and_dependency_group_campaign_previews_are_target_aware(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    repo = _repo(
        root,
        "api",
        "[project]\nname='api'\nversion='0.1'\nrequires-python='>=3.12,<4'\n"
        "[dependency-groups]\ndev=['pytest>=8', 'ruff>=0.12']\n",
    )
    (repo / ".python-version").write_text("3.12\n", encoding="utf-8")
    state = LocalState(LocalDatabase(tmp_path / "state.db"))
    state.add_location(root)
    _ready(state, repo)
    repositories = RepositoryService(state, DiscoveryService())
    service = CampaignService(repositories, state)

    python = service.python_preview(PythonTarget(version="3.13"))
    assert python.affected == 1
    assert python.repositories[0].current_pin == "3.12"
    assert python.repositories[0].readiness_state is ReadinessState.READY

    minimum = service.python_preview(
        PythonTarget(version="3.13", mode=PythonCampaignMode.MINIMUM_SUPPORTED)
    )
    assert minimum.affected == 1
    assert minimum.review_required == 0

    group = service.group_preview(DependencyGroupTarget(group="dev"))
    assert group.affected == 1
    assert group.repositories[0].packages == ["pytest>=8", "ruff>=0.12"]
    assert group.repositories[0].readiness_state is ReadinessState.READY


def test_saved_workflow_runs_capabilities_sequentially_and_persists_resolution(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    _repo(root, "api", "[project]\nname='api'\nversion='0.1'\n")
    database = LocalDatabase(tmp_path / "state.db")
    state = LocalState(database)
    state.add_location(root)
    fleet, manager, _, _ = fleet_stack(state, _RecipeRunner())
    definitions = WorkflowDefinitionStore(database)
    executions = WorkflowExecutionStore(database)
    engine = WorkflowExecutionEngine(definitions, executions, manager)
    service = WorkflowService(definitions, executions, engine, proven_runtime_safety(database))
    definition = service.create(
        WorkflowCreate(
            name="Health",
            steps=[
                WorkflowStep(action=OperationAction.RECIPE, target=UvRecipeTarget(recipe=UvRecipeId.LOCK_CHECK)),
                WorkflowStep(action=OperationAction.RECIPE, target=UvRecipeTarget(recipe=UvRecipeId.AUDIT)),
            ],
        )
    )
    execution = service.start(definition.workflow_id)
    deadline = time.monotonic() + 5
    while execution.finished_at is None and time.monotonic() < deadline:
        time.sleep(0.02)
        engine.advance_all()
        execution = executions.executions(definition.workflow_id, limit=1)[0]
    assert execution.status is WorkflowExecutionStatus.COMPLETED
    assert len(execution.fleet_run_ids) == 2
    assert execution.attention_count == 0
    assert service.catalog().workflows[0].health_change is WorkflowHealthChange.FIRST_RUN

    # A second clean execution is a stable health signal, not another issue-history object.
    execution = service.start(definition.workflow_id)
    while execution.finished_at is None and time.monotonic() < deadline + 5:
        time.sleep(0.02)
        engine.advance_all()
        execution = executions.executions(definition.workflow_id, limit=1)[0]
    assert service.catalog().workflows[0].health_change is WorkflowHealthChange.UNCHANGED


def test_campaign_runner_uses_uv_native_group_and_python_commands(tmp_path: Path, monkeypatch) -> None:
    from uv_fleet.integrations.campaigns import CampaignRunner
    from uv_fleet.engine.command import CommandResult

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "pyproject.toml").write_text(
        "[project]\nname='demo'\nversion='0.1'\nrequires-python='>=3.12,<4'\n",
        encoding="utf-8",
    )
    (repo / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    seen: list[tuple[str, ...]] = []

    def fake(*argv: str, **kwargs):
        del kwargs
        seen.append(argv)
        return CommandResult(0, "ok", "")

    monkeypatch.setattr("uv_fleet.integrations.dependency_group_campaign.run_command", fake)
    monkeypatch.setattr("uv_fleet.integrations.python_campaign.run_command", fake)
    runner = CampaignRunner()
    group = runner.run(
        repo,
        OperationAction.PLAN,
        fleet_run_id="fleet-group",
        target=DependencyGroupTarget(group="dev"),
        cancel_requested=None,
    )
    python = runner.run(
        repo,
        OperationAction.PLAN,
        fleet_run_id="fleet-python",
        target=PythonTarget(version="3.13"),
        cancel_requested=None,
    )
    assert seen[0] == ("uv", "lock", "--upgrade-group", "dev", "--dry-run")
    assert seen[1] == ("uv", "sync", "--dry-run", "--python", "3.13")
    assert group.report.repository_verdict is Verdict.READY
    assert python.report.repository_verdict is Verdict.READY


def test_minimum_python_campaign_surfaces_manual_review_without_selecting_it(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    automatic = _repo(
        root,
        "automatic",
        "[project]\nname='automatic'\nversion='0.1'\nrequires-python='>=3.12,<4'\n",
    )
    manual = _repo(
        root,
        "manual",
        "[project]\nname='manual'\nversion='0.1'\nrequires-python='>=3.11,!=3.12.*'\n",
    )
    state = LocalState(LocalDatabase(tmp_path / "state.db"))
    state.add_location(root)
    _ready(state, automatic)
    _ready(state, manual)
    preview = CampaignService(RepositoryService(state, DiscoveryService()), state).python_preview(
        PythonTarget(version="3.13", mode=PythonCampaignMode.MINIMUM_SUPPORTED)
    )

    assert preview.affected == 2
    assert preview.review_required == 1
    manual_row = next(row for row in preview.repositories if row.repository.name == "manual")
    assert manual_row.automatic_target_eligible is False
    assert manual_row.safe_for_update is False


def test_watch_mode_rejects_mutating_capabilities() -> None:
    import pytest
    from types import SimpleNamespace

    service = WorkflowService(
        SimpleNamespace(),  # type: ignore[arg-type]
        SimpleNamespace(),  # type: ignore[arg-type]
        SimpleNamespace(),  # type: ignore[arg-type]
        SimpleNamespace(),  # type: ignore[arg-type]
    )
    request = WorkflowCreate(
        name="Unsafe watch",
        enabled=True,
        interval_minutes=60,
        steps=[
            WorkflowStep(
                action=OperationAction.RECIPE,
                target=UvRecipeTarget(recipe=UvRecipeId.RUN_TASK, task="pytest"),
            )
        ],
    )

    with pytest.raises(CapabilityUnavailable, match="read-only"):
        service.create(request)
