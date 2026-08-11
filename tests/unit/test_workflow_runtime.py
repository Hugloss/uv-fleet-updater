from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest

from uv_fleet import __version__
from uv_fleet.core.errors import MigrationSourceUnsupported
from uv_fleet.core.models.target import UvRecipeTarget
from uv_fleet.core.vocabulary import MigrationSource, UvRecipeId
from uv_fleet.integrations.migration_plan import automatic_migration_plan
from uv_fleet.integrations.recipe_advisories import extract_security_findings
from uv_fleet.integrations.recipe_command import prepare_recipe_command

ROOT = Path(__file__).resolve().parents[2]


def test_release_identity_includes_frontend_and_openapi() -> None:
    expected = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    frontend = json.loads((ROOT / "ux" / "package.json").read_text(encoding="utf-8"))
    openapi = json.loads((ROOT / "ux" / "openapi.json").read_text(encoding="utf-8"))

    assert __version__ == expected
    assert project["project"]["version"] == expected
    assert frontend["version"] == expected
    assert openapi["info"]["version"] == expected


def test_recipe_command_owner_cleans_temporary_build_output() -> None:
    target = UvRecipeTarget(recipe=UvRecipeId.BUILD)
    with prepare_recipe_command(target) as prepared:
        assert prepared.temporary_output is not None
        temporary_path = Path(prepared.temporary_output.name)
        assert temporary_path.is_dir()
        assert str(temporary_path) in prepared.argv
    assert not temporary_path.exists()


def test_recipe_advisory_parser_preserves_nested_fixed_versions() -> None:
    findings = extract_security_findings(
        {
            "package": {"name": "demo", "version": "1.0"},
            "advisories": [
                {
                    "id": "GHSA-demo",
                    "aliases": ["CVE-2026-0001"],
                    "summary": "demo advisory",
                    "affected": [
                        {
                            "ranges": [
                                {"events": [{"introduced": "0"}, {"fixed": "1.2"}]}
                            ]
                        }
                    ],
                }
            ],
        }
    )

    assert len(findings) == 1
    assert findings[0].advisory_id == "GHSA-demo"
    assert findings[0].package == "demo"
    assert findings[0].version == "1.0"
    assert findings[0].fixed_versions == ["1.2"]


def test_migration_plan_is_pure_and_source_specific() -> None:
    pyproject = automatic_migration_plan(
        MigrationSource.PYPROJECT,
        has_compiled_requirements=False,
    )
    assert pyproject.steps[0] == ("uv", "lock")
    assert pyproject.allowed_changed_files == frozenset({"uv.lock"})

    pip_tools = automatic_migration_plan(
        MigrationSource.PIP_TOOLS,
        has_compiled_requirements=True,
    )
    assert ("-c", "requirements.txt") == pip_tools.steps[1][-2:]
    assert pip_tools.allowed_changed_files == frozenset({"pyproject.toml", "uv.lock"})


def test_migration_plan_rejects_unsupported_source_with_typed_domain_error() -> None:
    with pytest.raises(MigrationSourceUnsupported):
        automatic_migration_plan(
            MigrationSource.POETRY,
            has_compiled_requirements=False,
        )


def test_workflow_runtime_architecture_rules_are_registered() -> None:
    from uv_fleet.services.architecture_rules import architecture_rule

    for rule_id in ("REL-001", "INT-001", "MIG-001", "ENG-001", "I18N-002", "ARCH-001", "WF-001"):
        assert architecture_rule(rule_id).rule_id == rule_id


def test_workflow_advance_observes_active_fleet_run_once(tmp_path: Path) -> None:
    """A run that turns terminal between reads must not start the same workflow step twice."""
    from uv_fleet.core.models.run import FleetRunDetail, FleetRunProgress, FleetRunState
    from uv_fleet.core.models.workflow import WorkflowCreate, WorkflowStep
    from uv_fleet.core.time import utc_now
    from uv_fleet.core.vocabulary import FleetRunStatus, OperationAction, WorkflowExecutionStatus
    from uv_fleet.runtime.database import LocalDatabase
    from uv_fleet.runtime.workflow_definitions import WorkflowDefinitionStore
    from uv_fleet.runtime.workflow_executions import WorkflowExecutionStore
    from uv_fleet.services.workflow_execution import WorkflowExecutionEngine

    database = LocalDatabase(tmp_path / "workflow-race.db")
    definitions = WorkflowDefinitionStore(database)
    executions = WorkflowExecutionStore(database)
    definition = definitions.create(
        WorkflowCreate(
            name="Single observation",
            steps=[
                WorkflowStep(
                    action=OperationAction.RECIPE,
                    target=UvRecipeTarget(recipe=UvRecipeId.LOCK_CHECK),
                ),
                WorkflowStep(
                    action=OperationAction.RECIPE,
                    target=UvRecipeTarget(recipe=UvRecipeId.AUDIT),
                ),
            ],
        )
    )
    execution = executions.begin(definition, expected_durable_revision=database.durable_revision()).model_copy(
        update={
            "status": WorkflowExecutionStatus.RUNNING,
            "fleet_run_ids": ["fleet-observed-once"],
        }
    )
    execution = executions.save(execution)
    now = utc_now()
    target = UvRecipeTarget(recipe=UvRecipeId.LOCK_CHECK)
    running = FleetRunDetail(
        run=FleetRunState(
            fleet_run_id="fleet-observed-once",
            action=OperationAction.RECIPE,
            target=target,
            status=FleetRunStatus.RUNNING,
            targets=[],
            accepted_at=now,
            started_at=now,
            progress=FleetRunProgress(total=0, completed=0, succeeded=0, failed=0),
        )
    )
    completed = FleetRunDetail(
        run=running.run.model_copy(
            update={"status": FleetRunStatus.COMPLETED, "finished_at": now}
        )
    )

    class _ChangingRunReader:
        def __init__(self) -> None:
            self.get_calls = 0
            self.start_calls = 0

        def get(self, _fleet_run_id: str) -> FleetRunDetail:
            self.get_calls += 1
            return running if self.get_calls == 1 else completed

        def start(self, *args: object, **kwargs: object) -> object:
            del args, kwargs
            self.start_calls += 1
            raise AssertionError("same workflow step must not be started from a second observation")

    runs = _ChangingRunReader()
    engine = WorkflowExecutionEngine(definitions, executions, runs)  # type: ignore[arg-type]
    result = engine.advance(execution)
    assert result == execution
    assert runs.get_calls == 1
    assert runs.start_calls == 0
