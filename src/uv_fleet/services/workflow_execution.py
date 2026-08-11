from __future__ import annotations

from uv_fleet.core.errors import (
    ExecutionBusy,
    FleetDomainError,
    RunNotFound,
    RuntimeQuiescing,
    WorkflowExecutionStale,
)
from uv_fleet.core.models.run import FleetRunDetail
from uv_fleet.core.workflow_transitions import transition_workflow_after_run
from uv_fleet.core.models.workflow import WorkflowExecution, WorkflowExecutionPlan, WorkflowFailure
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import WorkflowExecutionStatus, WorkflowFailureStage
from uv_fleet.runtime.workflow_definitions import WorkflowDefinitionStore
from uv_fleet.runtime.workflow_executions import WorkflowExecutionStore
from uv_fleet.services.run_manager import FleetRunManager


class WorkflowExecutionEngine:
    """Own one workflow lifecycle with durable compare-and-set step admission."""

    def __init__(self, definitions: WorkflowDefinitionStore, executions: WorkflowExecutionStore, runs: FleetRunManager) -> None:
        self._definitions = definitions
        self._executions = executions
        self._runs = runs

    def start(self, workflow_id: str, *, expected_durable_revision: int) -> WorkflowExecution:
        definition = self._definitions.get(workflow_id)
        return self.advance(
            self._executions.begin(definition, expected_durable_revision=expected_durable_revision)
        )

    def advance(self, execution: WorkflowExecution) -> WorkflowExecution:
        current = self._executions.get(execution.workflow_run_id)
        if current.finished_at is not None:
            return current
        plan = current.plan
        try:
            if self._current_step_is_claimed(current):
                detail = self._claimed_run_detail(current)
                if detail is None:
                    return self._start_claimed_step(plan, current)
                if not detail.run.status.terminal:
                    return current
                current = self._advance_completed_run(plan, current, detail)
                if current.finished_at is not None:
                    return current
            claimed = self._executions.claim_current_step(current)
            if claimed.finished_at is not None or claimed.step_index != current.step_index:
                return claimed
            return self._start_claimed_step(plan, claimed)
        except WorkflowExecutionStale:
            return self._executions.latest(current.workflow_run_id)

    def advance_all(self) -> None:
        for execution in self._executions.active():
            try:
                self.advance(execution)
            except WorkflowExecutionStale:
                continue
            except FleetDomainError as exc:
                self._finish(
                    execution,
                    WorkflowExecutionStatus.FAILED,
                    execution.attention_count,
                    WorkflowFailure.from_exception(exc, stage=WorkflowFailureStage.ADVANCE),
                )

    @staticmethod
    def _current_step_is_claimed(execution: WorkflowExecution) -> bool:
        return len(execution.fleet_run_ids) > execution.step_index

    def _claimed_run_detail(self, execution: WorkflowExecution) -> FleetRunDetail | None:
        fleet_run_id = execution.fleet_run_ids[execution.step_index]
        try:
            return self._runs.get(fleet_run_id)
        except RunNotFound:
            return None

    def _advance_completed_run(
        self,
        plan: WorkflowExecutionPlan,
        execution: WorkflowExecution,
        detail: FleetRunDetail,
    ) -> WorkflowExecution:
        transition = transition_workflow_after_run(plan, execution, detail)
        if transition.terminal:
            return self._finish(
                execution,
                transition.status,
                transition.attention_count,
                transition.failure,
            )
        return self._executions.save(
            execution.model_copy(
                update={
                    "step_index": transition.step_index,
                    "attention_count": transition.attention_count,
                    "status": transition.status,
                }
            )
        )


    def _start_claimed_step(self, plan: WorkflowExecutionPlan, execution: WorkflowExecution) -> WorkflowExecution:
        if not self._current_step_is_claimed(execution):
            return execution
        step = plan.steps[execution.step_index]
        fleet_run_id = execution.fleet_run_ids[execution.step_index]
        try:
            self._runs.start(
                step.action,
                target=step.target,
                repository_ids=set(step.repository_ids) if step.repository_ids else None,
                fleet_run_id=fleet_run_id,
            )
        except (ExecutionBusy, RuntimeQuiescing):
            return self._executions.latest(execution.workflow_run_id)
        except FleetDomainError as exc:
            return self._finish(
                execution,
                WorkflowExecutionStatus.FAILED,
                execution.attention_count,
                WorkflowFailure.from_exception(exc, stage=WorkflowFailureStage.ADMISSION),
            )
        return self._executions.latest(execution.workflow_run_id)

    def _finish(
        self,
        execution: WorkflowExecution,
        status: WorkflowExecutionStatus,
        attention: int,
        failure: WorkflowFailure | None = None,
    ) -> WorkflowExecution:
        try:
            return self._executions.save(
                execution.model_copy(
                    update={
                        "status": status,
                        "attention_count": attention,
                        "failure": failure,
                        "finished_at": utc_now(),
                    }
                )
            )
        except WorkflowExecutionStale:
            return self._executions.latest(execution.workflow_run_id)
