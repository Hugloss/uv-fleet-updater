from __future__ import annotations

from dataclasses import dataclass

from uv_fleet.core.models.run import FleetRunDetail, fleet_run_outcome
from uv_fleet.core.models.workflow import WorkflowExecution, WorkflowExecutionPlan, WorkflowFailure
from uv_fleet.core.vocabulary import (
    FleetRunOutcome,
    WorkflowExecutionStatus,
    WorkflowFailureStage,
)


@dataclass(frozen=True, slots=True)
class WorkflowTransition:
    status: WorkflowExecutionStatus
    step_index: int
    attention_count: int
    failure: WorkflowFailure | None = None
    terminal: bool = False


def transition_workflow_after_run(
    plan: WorkflowExecutionPlan,
    execution: WorkflowExecution,
    detail: FleetRunDetail,
) -> WorkflowTransition:
    """Pure owner for interpreting one terminal FleetRun into the next workflow state."""
    outcome = fleet_run_outcome(detail.run)
    attention = execution.attention_count + detail.run.progress.needs_attention
    if outcome is FleetRunOutcome.CANCELLED:
        return WorkflowTransition(
            status=WorkflowExecutionStatus.CANCELLED,
            step_index=execution.step_index,
            attention_count=attention,
            terminal=True,
        )
    if outcome is FleetRunOutcome.FAILED:
        failure = detail.run.failure
        workflow_failure = WorkflowFailure(
            code=failure.code if failure else "FLEET_RUN_FAILED",
            kind=failure.kind if failure else WorkflowFailure.from_exception(
                RuntimeError("Fleet run failed"), stage=WorkflowFailureStage.FLEET_RUN
            ).kind,
            retryable=failure.retryable if failure else False,
            stage=WorkflowFailureStage.FLEET_RUN,
            message=failure.message if failure else "Fleet run failed",
        )
        return WorkflowTransition(
            status=WorkflowExecutionStatus.FAILED,
            step_index=execution.step_index,
            attention_count=attention,
            failure=workflow_failure,
            terminal=True,
        )
    if outcome is FleetRunOutcome.ATTENTION_REQUIRED and plan.stop_on_attention:
        return WorkflowTransition(
            status=WorkflowExecutionStatus.ATTENTION_REQUIRED,
            step_index=execution.step_index,
            attention_count=attention,
            terminal=True,
        )
    next_index = execution.step_index + 1
    if next_index >= len(plan.steps):
        return WorkflowTransition(
            status=(
                WorkflowExecutionStatus.ATTENTION_REQUIRED
                if attention
                else WorkflowExecutionStatus.COMPLETED
            ),
            step_index=execution.step_index,
            attention_count=attention,
            terminal=True,
        )
    return WorkflowTransition(
        status=WorkflowExecutionStatus.QUEUED,
        step_index=next_index,
        attention_count=attention,
    )
