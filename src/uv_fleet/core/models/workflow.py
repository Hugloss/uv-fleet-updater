from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from uv_fleet.core.capabilities import capability_for
from uv_fleet.core.models.enums import (
    CommandSafety,
    OperationAction,
    WorkflowExecutionStatus,
    WorkflowHealthChange,
)
from uv_fleet.core.models.target import OperationTarget


class WorkflowStep(BaseModel):
    action: OperationAction
    target: OperationTarget | None = None
    repository_ids: list[str] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def validate_capability(self) -> "WorkflowStep":
        capability = capability_for(self.action, self.target)
        if not capability.descriptor.fleet_supported:
            raise ValueError(f"Workflow capability is not fleet-supported: {capability.capability_id}")
        if self.repository_ids is not None and len(self.repository_ids) != len(set(self.repository_ids)):
            raise ValueError("Workflow repository_ids must be unique")
        return self


class WorkflowDefinition(BaseModel):
    workflow_id: str
    name: str = Field(min_length=1, max_length=80)
    enabled: bool = False
    interval_minutes: int | None = Field(default=None, ge=1, le=10080)
    run_on_start: bool = False
    stop_on_attention: bool = True
    steps: list[WorkflowStep] = Field(min_length=1, max_length=20)
    created_at: AwareDatetime
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def validate_schedule(self) -> "WorkflowDefinition":
        _validate_schedule(self.enabled, self.interval_minutes, self.run_on_start, self.steps)
        return self


class WorkflowCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    enabled: bool = False
    interval_minutes: int | None = Field(default=None, ge=1, le=10080)
    run_on_start: bool = False
    stop_on_attention: bool = True
    steps: list[WorkflowStep] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def validate_schedule(self) -> "WorkflowCreate":
        _validate_schedule(self.enabled, self.interval_minutes, self.run_on_start, self.steps)
        return self


class WorkflowExecution(BaseModel):
    workflow_run_id: str
    workflow_id: str
    status: WorkflowExecutionStatus
    step_index: int = Field(ge=0)
    fleet_run_ids: list[str] = Field(default_factory=list)
    attention_count: int = Field(default=0, ge=0)
    error: str | None = None
    started_at: AwareDatetime
    finished_at: AwareDatetime | None = None


class WorkflowStatus(BaseModel):
    definition: WorkflowDefinition
    latest_execution: WorkflowExecution | None = None
    health_change: WorkflowHealthChange | None = None


class WorkflowCatalog(BaseModel):
    workflows: list[WorkflowStatus] = Field(default_factory=list)


def _validate_schedule(
    enabled: bool,
    interval_minutes: int | None,
    run_on_start: bool,
    steps: list[WorkflowStep],
) -> None:
    if not enabled:
        return
    if interval_minutes is None and not run_on_start:
        raise ValueError("Enabled workflows need an interval or run_on_start")
    unsafe = [
        capability_for(step.action, step.target).capability_id
        for step in steps
        if capability_for(step.action, step.target).descriptor.safety is not CommandSafety.READ_ONLY
    ]
    if unsafe:
        raise ValueError(
            "Watch mode only schedules read-only capabilities: " + ", ".join(unsafe)
        )
