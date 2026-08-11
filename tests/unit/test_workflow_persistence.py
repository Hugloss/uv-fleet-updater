from pathlib import Path

from uv_fleet.core.errors import ExecutionBusy
from uv_fleet.core.models.workflow import WorkflowCreate, WorkflowFailure
from uv_fleet.core.vocabulary import WorkflowExecutionStatus, WorkflowFailureStage
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.workflow_definitions import WorkflowDefinitionStore
from uv_fleet.runtime.workflow_executions import WorkflowExecutionStore


def test_workflow_failure_round_trips_as_structured_fact(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "workflow.db")
    definitions = WorkflowDefinitionStore(database)
    executions = WorkflowExecutionStore(database)
    definition = definitions.create(WorkflowCreate(name="Health", steps=[{"action": "init"}]))
    execution = executions.begin(definition, expected_durable_revision=database.durable_revision())
    failure = WorkflowFailure.from_exception(ExecutionBusy("busy"), stage=WorkflowFailureStage.ADMISSION)
    executions.save(
        execution.model_copy(
            update={
                "status": WorkflowExecutionStatus.FAILED,
                "failure": failure,
                "finished_at": execution.started_at,
            }
        )
    )

    stored = executions.executions(definition.workflow_id, limit=1)[0]
    assert stored.failure is not None
    assert stored.failure.code == "EXECUTION_BUSY"
    assert stored.failure.retryable is True
    assert stored.failure.stage is WorkflowFailureStage.ADMISSION


def test_architecture_registry_resolves_every_rule() -> None:
    import sys

    scripts = Path(__file__).resolve().parents[2] / "scripts"
    sys.path.insert(0, str(scripts))
    try:
        from architecture.check_registry import registered_checks
        from uv_fleet.services.architecture_rules import ARCHITECTURE_RULES

        registered = registered_checks()
    finally:
        sys.path.remove(str(scripts))

    assert [rule.rule_id for rule, _ in registered] == [rule.rule_id for rule in ARCHITECTURE_RULES]
