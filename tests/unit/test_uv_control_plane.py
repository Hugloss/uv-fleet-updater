from __future__ import annotations

import time
from pathlib import Path

from uv_fleet.core.vocabulary import (
    CommandSafety,
    ExecutionStatus,
    FleetScope,
    OperationAction,
    UvRecipeId,
    Verdict,
)
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import OperationExecution, OperationReport
from uv_fleet.core.models.provenance import create_operation_provenance
from uv_fleet.core.models.recipe import SecurityFinding, UvRecipeResult
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import OperationTarget, UvRecipeTarget
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.coordinator import ExecutionCoordinator
from uv_fleet.runtime.execution import ExecutionLeaseManager
from uv_fleet.runtime.state import LocalState
from uv_fleet.services.command_center import CommandCenterService
from uv_fleet.services.discovery import DiscoveryService
from uv_fleet.services.fleet import FleetService
from uv_fleet.services.migration import MigrationService
from uv_fleet.services.operations import OperationService
from uv_fleet.services.repositories import RepositoryService
from uv_fleet.services.run_manager import FleetRunManager
from uv_fleet.services.security import SecurityService


class ControlPlaneRunner:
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
        if action is OperationAction.INIT:
            report = OperationReport(
                action=action,
                provenance=create_operation_provenance(identity, fleet_run_id=fleet_run_id),
                repository=identity,
                execution_status=ExecutionStatus.COMPLETED,
                repository_verdict=Verdict.READY,
                reason_code=ReasonCode.READY,
            )
            return OperationExecution(returncode=0, stdout="", stderr="", report=report)
        assert action is OperationAction.RECIPE
        assert isinstance(target, UvRecipeTarget)
        findings = []
        structured_output = None
        sbom_component_count = None
        verdict = Verdict.READY
        reason = ReasonCode.READY
        if target.recipe is UvRecipeId.AUDIT and repository.name == "api-b":
            findings = [SecurityFinding(advisory_id="GHSA-demo", package="httpx", fixed_versions=["0.28.1"])]
            verdict = Verdict.MANUAL_ACTION_REQUIRED
            reason = ReasonCode.VULNERABILITIES_FOUND
        if target.recipe is UvRecipeId.SBOM:
            structured_output = {"bomFormat": "CycloneDX", "components": [{"name": repository.name}]}
            sbom_component_count = 1
        report = OperationReport(
            action=action,
            target=target,
            provenance=create_operation_provenance(identity, fleet_run_id=fleet_run_id),
            repository=identity,
            execution_status=ExecutionStatus.COMPLETED,
            repository_verdict=verdict,
            reason_code=reason,
            recipe=UvRecipeResult(
                recipe=target.recipe,
                safety=CommandSafety.READ_ONLY,
                argv=["uv", target.recipe.value.lower()],
                exit_code=0,
                findings=findings,
                structured_output=structured_output,
                sbom_component_count=sbom_component_count,
            ),
        )
        return OperationExecution(returncode=0, stdout="", stderr="", report=report)


def _repository(root: Path, name: str, pyproject: str | None = None, *, uv_lock: bool = True) -> Path:
    repository = root / name
    repository.mkdir(parents=True)
    (repository / ".git").mkdir()
    if pyproject is not None:
        (repository / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    if uv_lock:
        (repository / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    return repository


def _finish(manager: FleetRunManager, target: UvRecipeTarget):
    started = manager.start(OperationAction.RECIPE, target=target)
    deadline = time.monotonic() + 3
    detail = manager.get(started.fleet_run_id)
    while not detail.run.status.terminal and time.monotonic() < deadline:
        time.sleep(0.01)
        detail = manager.get(started.fleet_run_id)
    assert detail.run.status.terminal
    return detail


def test_command_center_and_security_are_target_aware_journal_projections(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    project = "[project]\nname='demo'\nversion='0.1.0'\ndependencies=['httpx']\n"
    _repository(root, "api-a", project)
    _repository(root, "api-b", project)
    database = LocalDatabase(tmp_path / "state.db")
    state = LocalState(database)
    state.add_location(root)
    repositories = RepositoryService(state, DiscoveryService())
    leases = ExecutionLeaseManager(database)
    fleet = FleetService(
        repositories,
        OperationService(ControlPlaneRunner(), state.journal, ExecutionCoordinator(leases)),
        state,
        MigrationService(state),
    )
    manager = FleetRunManager(fleet, state.journal, ExecutionCoordinator(leases))

    _finish(manager, UvRecipeTarget(recipe=UvRecipeId.LOCK_CHECK))
    _finish(manager, UvRecipeTarget(recipe=UvRecipeId.AUDIT))
    sbom_run = _finish(manager, UvRecipeTarget(recipe=UvRecipeId.SBOM))

    center = CommandCenterService(repositories, state).status()
    lock = next(row for row in center.recipes if row.spec.recipe is UvRecipeId.LOCK_CHECK)
    audit = next(row for row in center.recipes if row.spec.recipe is UvRecipeId.AUDIT)
    assert (lock.successful, lock.needs_attention, lock.not_run) == (2, 0, 0)
    assert (audit.successful, audit.needs_attention, audit.not_run) == (1, 1, 0)
    assert len(audit.attention_repository_ids) == 1

    security = SecurityService(repositories, state).summary()
    assert security.audited == 2
    assert security.clean == 1
    assert security.affected_repositories == 1
    assert len(security.findings) == 1
    assert security.findings[0].advisory_id == "GHSA-demo"
    assert security.findings[0].fixed_versions == ["0.28.1"]
    assert [repo.name for repo in security.findings[0].repositories] == ["api-b"]

    bundle = SecurityService(repositories, state).sbom_bundle(sbom_run.run.fleet_run_id)
    assert len(bundle.documents) == 2
    assert {document.repository.name for document in bundle.documents} == {"api-a", "api-b"}
    assert all(document.component_count == 1 for document in bundle.documents)
    assert all(document.document["bomFormat"] == "CycloneDX" for document in bundle.documents)


def test_adopt_uv_preview_expands_beyond_normal_pyproject_discovery_safely(tmp_path: Path) -> None:
    root = tmp_path / "repos"
    _repository(root, "already", "[project]\nname='already'\nversion='0.1'\n", uv_lock=True)
    _repository(root, "pep621", "[project]\nname='pep621'\nversion='0.1'\n", uv_lock=False)
    _repository(root, "poetry", "[tool.poetry]\nname='poetry'\nversion='0.1'\n", uv_lock=False)
    piptools = _repository(root, "piptools", None, uv_lock=False)
    (piptools / "requirements.in").write_text("httpx\n", encoding="utf-8")
    (piptools / "requirements.txt").write_text("httpx==0.28.0\n", encoding="utf-8")

    state = LocalState(LocalDatabase(tmp_path / "state.db"))
    state.add_location(root)
    migration = MigrationService(state)
    preview = migration.preview()

    assert preview.discovered == 4
    assert preview.already_uv == 1
    assert preview.safe_automatic == 2
    assert preview.review_required == 1
    assert preview.unsupported == 0
    safe_names = {entry.repository.name for entry in migration.safe_targets(state.read_view())}
    assert safe_names == {"pep621", "piptools"}


def test_recipe_target_never_uses_shell_string_parsing() -> None:
    target = UvRecipeTarget(recipe=UvRecipeId.RUN_TASK, task="pytest", args=["-q", "tests/unit"])
    assert target.task == "pytest"
    assert target.args == ["-q", "tests/unit"]


def test_adopt_uv_runner_creates_local_review_commit_without_push(tmp_path: Path, monkeypatch) -> None:
    import subprocess
    from uv_fleet.core.models.target import MigrationTarget
    from uv_fleet.integrations.commands import CommandResult, run_command as real_run_command
    from uv_fleet.integrations.migration import MigrationRunner

    repository = tmp_path / "pep621"
    repository.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=repository, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repository, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repository, check=True)
    (repository / "pyproject.toml").write_text("[project]\nname='pep621'\nversion='0.1.0'\n", encoding="utf-8")
    subprocess.run(["git", "add", "pyproject.toml"], cwd=repository, check=True)
    subprocess.run(["git", "commit", "-m", "baseline"], cwd=repository, check=True, capture_output=True)

    def fake_command(*argv: str, **kwargs):
        if argv[0] != "uv":
            return real_run_command(*argv, **kwargs)
        if argv[:2] == ("uv", "lock") and "--check" not in argv:
            (repository / "uv.lock").write_text("version = 1\n", encoding="utf-8")
        if argv[:2] == ("uv", "sync"):
            (repository / ".venv").mkdir(exist_ok=True)
        return CommandResult(returncode=0, stdout="", stderr="")

    monkeypatch.setattr("uv_fleet.integrations.migration.run_command", fake_command)
    execution = MigrationRunner().run(repository, MigrationTarget())

    assert execution.report.reason_code is ReasonCode.MIGRATION_APPLIED
    assert execution.report.migration is not None
    assert execution.report.migration.branch is not None
    assert execution.report.migration.branch.startswith("chore/uv-fleet/adopt-uv-")
    assert execution.report.migration.commit
    status = subprocess.run(["git", "status", "--porcelain"], cwd=repository, check=True, capture_output=True, text=True).stdout
    assert status == ""
    assert not (repository / ".venv").exists()
    remotes = subprocess.run(["git", "remote"], cwd=repository, check=True, capture_output=True, text=True).stdout
    assert remotes == ""


def test_preview_uv_recipes_enable_only_their_required_feature_gate(tmp_path: Path) -> None:
    from uv_fleet.integrations.recipes import UvRecipeRunner

    repository = tmp_path / "repo"
    repository.mkdir()
    expectations = {
        UvRecipeId.FORMAT_CHECK: ("format-command", "format"),
        UvRecipeId.TYPE_CHECK: ("check-command", "check"),
        UvRecipeId.AUDIT: ("audit-command,json-output", "audit"),
        UvRecipeId.SBOM: ("sbom-export", "export"),
    }
    for recipe, (feature, command) in expectations.items():
        argv, temporary = UvRecipeRunner._argv(repository, UvRecipeTarget(recipe=recipe))
        assert argv[:4] == ["uv", "--preview-features", feature, command]
        assert temporary is None

    check_argv, _ = UvRecipeRunner._argv(repository, UvRecipeTarget(recipe=UvRecipeId.TYPE_CHECK))
    assert "--isolated" in check_argv
    assert "--locked" in check_argv
