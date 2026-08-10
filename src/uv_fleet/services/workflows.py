from __future__ import annotations

import threading
from datetime import timedelta

from uv_fleet.core.errors import ExecutionBusy, FleetDomainError, WorkflowExecutionActive
from uv_fleet.core.vocabulary import (
    FleetRunOutcome,
    OperationAction,
    UvRecipeId,
    WorkflowExecutionStatus,
    WorkflowHealthChange,
)
from uv_fleet.core.models.run import fleet_run_outcome
from uv_fleet.core.models.target import UvRecipeTarget
from uv_fleet.core.models.workflow import (
    WorkflowCatalog,
    WorkflowCreate,
    WorkflowDefinition,
    WorkflowExecution,
    WorkflowStatus,
    WorkflowStep,
)
from uv_fleet.core.time import utc_now
from uv_fleet.runtime.workflows import WorkflowStore
from uv_fleet.services.run_manager import FleetRunManager


class WorkflowService:
    """Saved capability workflows; each step executes through canonical fleet runs."""

    def __init__(self, store: WorkflowStore, runs: FleetRunManager) -> None:
        self._store = store
        self._runs = runs

    def catalog(self) -> WorkflowCatalog:
        return WorkflowCatalog(workflows=[self._status(item) for item in self._store.definitions()])

    def template_daily_health(self) -> WorkflowCreate:
        return WorkflowCreate(
            name="Daily health",
            enabled=False,
            interval_minutes=1440,
            stop_on_attention=False,
            steps=[
                WorkflowStep(action=OperationAction.RECIPE, target=UvRecipeTarget(recipe=UvRecipeId.LOCK_CHECK)),
                WorkflowStep(action=OperationAction.RECIPE, target=UvRecipeTarget(recipe=UvRecipeId.OUTDATED)),
                WorkflowStep(action=OperationAction.RECIPE, target=UvRecipeTarget(recipe=UvRecipeId.FORMAT_CHECK)),
                WorkflowStep(action=OperationAction.RECIPE, target=UvRecipeTarget(recipe=UvRecipeId.TYPE_CHECK)),
                WorkflowStep(action=OperationAction.RECIPE, target=UvRecipeTarget(recipe=UvRecipeId.AUDIT)),
            ],
        )

    def create(self, request: WorkflowCreate) -> WorkflowDefinition:
        return self._store.create(request)

    def replace(self, workflow_id: str, request: WorkflowCreate) -> WorkflowDefinition:
        return self._store.replace(workflow_id, request)

    def delete(self, workflow_id: str) -> None:
        self._store.delete(workflow_id)

    def start(self, workflow_id: str) -> WorkflowExecution:
        self._store.get(workflow_id)
        if any(item.workflow_id == workflow_id for item in self._store.active()):
            raise WorkflowExecutionActive(f"Workflow {workflow_id} already has an active execution")
        execution = self._store.begin(workflow_id)
        return self.advance(execution)

    def advance(self, execution: WorkflowExecution) -> WorkflowExecution:
        definition = self._store.get(execution.workflow_id)
        if execution.fleet_run_ids:
            detail = self._runs.get(execution.fleet_run_ids[-1])
            if not detail.run.status.terminal:
                return execution
            outcome = fleet_run_outcome(detail.run)
            attention = execution.attention_count + detail.run.progress.needs_attention
            if outcome is FleetRunOutcome.CANCELLED:
                return self._finish(execution, WorkflowExecutionStatus.CANCELLED, attention)
            if outcome is FleetRunOutcome.FAILED:
                return self._finish(execution, WorkflowExecutionStatus.FAILED, attention, detail.run.error)
            if outcome is FleetRunOutcome.ATTENTION_REQUIRED and definition.stop_on_attention:
                return self._finish(execution, WorkflowExecutionStatus.ATTENTION_REQUIRED, attention)
            next_index = execution.step_index + 1
            if next_index >= len(definition.steps):
                status = WorkflowExecutionStatus.ATTENTION_REQUIRED if attention else WorkflowExecutionStatus.COMPLETED
                return self._finish(execution, status, attention)
            execution = execution.model_copy(update={"step_index": next_index, "attention_count": attention})

        step = definition.steps[execution.step_index]
        try:
            run = self._runs.start(
                step.action,
                target=step.target,
                repository_ids=set(step.repository_ids) if step.repository_ids else None,
            )
        except ExecutionBusy:
            return execution
        except FleetDomainError as exc:
            return self._finish(execution, WorkflowExecutionStatus.FAILED, execution.attention_count, str(exc))
        execution = execution.model_copy(
            update={
                "status": WorkflowExecutionStatus.RUNNING,
                "fleet_run_ids": [*execution.fleet_run_ids, run.fleet_run_id],
            }
        )
        return self._store.save(execution)

    def advance_all(self) -> None:
        for execution in self._store.active():
            try:
                self.advance(execution)
            except FleetDomainError:
                continue

    def start_due(self, startup_seen: set[str]) -> None:
        now = utc_now()
        active_workflows = {item.workflow_id for item in self._store.active()}
        for definition in self._store.definitions():
            if not definition.enabled or definition.workflow_id in active_workflows:
                continue
            executions = self._store.executions(definition.workflow_id, limit=1)
            latest = executions[0] if executions else None
            due_startup = definition.run_on_start and definition.workflow_id not in startup_seen
            due_interval = definition.interval_minutes is not None and (
                latest is None or now >= latest.started_at + timedelta(minutes=definition.interval_minutes)
            )
            if not (due_startup or due_interval):
                continue
            startup_seen.add(definition.workflow_id)
            try:
                self.start(definition.workflow_id)
            except (WorkflowExecutionActive, ExecutionBusy):
                continue

    def _status(self, definition: WorkflowDefinition) -> WorkflowStatus:
        executions = self._store.executions(definition.workflow_id, limit=2)
        latest = executions[0] if executions else None
        change = _health_change(executions) if latest and latest.finished_at else None
        return WorkflowStatus(definition=definition, latest_execution=latest, health_change=change)

    def _finish(
        self,
        execution: WorkflowExecution,
        status: WorkflowExecutionStatus,
        attention: int,
        error: str | None = None,
    ) -> WorkflowExecution:
        return self._store.save(
            execution.model_copy(
                update={
                    "status": status,
                    "attention_count": attention,
                    "error": error,
                    "finished_at": utc_now(),
                }
            )
        )


class WorkflowScheduler:
    """Small local scheduler. It only advances saved workflows through FleetRunManager."""

    def __init__(self, service: WorkflowService, interval_seconds: float = 5.0) -> None:
        self._service = service
        self._interval = interval_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._startup_seen: set[str] = set()

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="uv-fleet-workflows", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=max(1.0, self._interval * 2))

    def tick(self) -> None:
        self._service.advance_all()
        self._service.start_due(self._startup_seen)

    def _loop(self) -> None:
        while not self._stop.wait(self._interval):
            try:
                self.tick()
            except Exception:
                # A scheduler failure must never crash the local API. The next tick retries from SQLite facts.
                continue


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
    return (
        WorkflowHealthChange.IMPROVED
        if current.attention_count < previous.attention_count
        else WorkflowHealthChange.REGRESSED
    )
