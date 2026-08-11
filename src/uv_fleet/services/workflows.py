from __future__ import annotations

from uv_fleet.core.capability_registry import resolve_capability_intent
from uv_fleet.core.errors import CapabilityUnavailable, ExecutionBusy, RuntimeSafetyStale, WorkflowExecutionActive
from uv_fleet.core.models.target import UvRecipeTarget
from uv_fleet.core.models.workflow import WorkflowCatalog, WorkflowCreate, WorkflowDefinition, WorkflowExecution, WorkflowStatus, WorkflowStep
from uv_fleet.core.vocabulary import CommandSafety, OperationAction, UvRecipeId, WorkflowHealthChange
from uv_fleet.runtime.workflow_definitions import WorkflowDefinitionStore
from uv_fleet.runtime.workflow_executions import WorkflowExecutionStore
from uv_fleet.services.workflow_execution import WorkflowExecutionEngine
from uv_fleet.services.workflow_schedule import workflow_is_due
from uv_fleet.services.runtime_safety import RuntimeSafetyService


class WorkflowService:
    """Public workflow facade; definitions, execution and scheduling have focused owners."""

    def __init__(
        self,
        definitions: WorkflowDefinitionStore,
        executions: WorkflowExecutionStore,
        engine: WorkflowExecutionEngine,
        runtime_safety: RuntimeSafetyService,
    ) -> None:
        self._definitions = definitions
        self._executions = executions
        self._engine = engine
        self._runtime_safety = runtime_safety

    def catalog(self) -> WorkflowCatalog:
        return WorkflowCatalog(workflows=[self._status(item) for item in self._definitions.definitions()])

    def template_daily_health(self) -> WorkflowCreate:
        recipes = (UvRecipeId.LOCK_CHECK, UvRecipeId.OUTDATED, UvRecipeId.FORMAT_CHECK, UvRecipeId.TYPE_CHECK, UvRecipeId.AUDIT)
        return WorkflowCreate(
            name="Daily health",
            enabled=False,
            interval_minutes=1440,
            stop_on_attention=False,
            steps=[WorkflowStep(action=OperationAction.RECIPE, target=UvRecipeTarget(recipe=recipe)) for recipe in recipes],
        )

    def create(self, request: WorkflowCreate) -> WorkflowDefinition:
        _validate_workflow_capabilities(request)
        return self._definitions.create(request)

    def replace(self, workflow_id: str, request: WorkflowCreate) -> WorkflowDefinition:
        _validate_workflow_capabilities(request)
        return self._definitions.replace(workflow_id, request)

    def delete(self, workflow_id: str) -> None:
        self._definitions.delete(workflow_id)

    def start(self, workflow_id: str) -> WorkflowExecution:
        for _ in range(3):
            proof = self._runtime_safety.admit_effects()
            assert proof.durable_revision is not None
            try:
                return self._engine.start(
                    workflow_id, expected_durable_revision=proof.durable_revision
                )
            except RuntimeSafetyStale:
                continue
        raise RuntimeSafetyStale(
            "Durable state kept changing while workflow admission was being established"
        )

    def tick(self, startup_seen: set[str]) -> None:
        if not self._runtime_safety.effects_allowed():
            return
        self._engine.advance_all()
        active = {item.workflow_id for item in self._executions.active()}
        for definition in self._definitions.definitions():
            if definition.workflow_id in active:
                continue
            latest_runs = self._executions.executions(definition.workflow_id, limit=1)
            if not workflow_is_due(definition, latest_runs[0] if latest_runs else None, startup_seen):
                continue
            startup_seen.add(definition.workflow_id)
            try:
                self.start(definition.workflow_id)
            except (WorkflowExecutionActive, ExecutionBusy):
                continue

    def _status(self, definition: WorkflowDefinition) -> WorkflowStatus:
        executions = self._executions.executions(definition.workflow_id, limit=2)
        latest = executions[0] if executions else None
        change = _health_change(executions) if latest and latest.finished_at else None
        return WorkflowStatus(definition=definition, latest_execution=latest, health_change=change)


def _health_change(executions: list[WorkflowExecution]) -> WorkflowHealthChange:
    current = executions[0]
    if len(executions) < 2 or executions[1].finished_at is None:
        return WorkflowHealthChange.FIRST_RUN
    previous = executions[1]
    if previous.attention_count == current.attention_count:
        return WorkflowHealthChange.UNCHANGED
    if previous.attention_count == 0 and current.attention_count > 0:
        return WorkflowHealthChange.NEW_ISSUES
    if previous.attention_count > 0 and current.attention_count == 0:
        return WorkflowHealthChange.RESOLVED
    return WorkflowHealthChange.IMPROVED if current.attention_count < previous.attention_count else WorkflowHealthChange.REGRESSED


def _validate_workflow_capabilities(request: WorkflowCreate) -> None:
    for step in request.steps:
        intent = resolve_capability_intent(step.action, step.target)
        if not intent.definition.fleet_supported:
            raise CapabilityUnavailable(
                f"Workflow capability is not fleet-supported: {intent.capability_id}"
            )
        if request.enabled and intent.definition.safety is not CommandSafety.READ_ONLY:
            raise CapabilityUnavailable(
                f"Watch mode only schedules read-only capabilities: {intent.capability_id}"
            )
