from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from uv_fleet.core.capability_registry import capability_for
from uv_fleet.core.errors import ErrorKind
from uv_fleet.core.vocabulary import (
    CommandSafety,
    OperationAction,
    WorkflowExecutionStatus,
    WorkflowHealthChange,
    WorkflowFailureStage,
)
from uv_fleet.core.models.target import OperationTarget


class WorkflowStep(BaseModel):
    action: OperationAction
    target: OperationTarget | None = None
    repository_ids: list[str] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def validate_capability(self) -> "WorkflowStep":
        capability = capability_for(self.action, self.target)
        if not capability.fleet_supported:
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


class WorkflowFailure(BaseModel):
    code: str
    kind: ErrorKind
    retryable: bool = False
    stage: WorkflowFailureStage
    message: str

    @classmethod
    def from_exception(cls, error: BaseException, *, stage: WorkflowFailureStage) -> "WorkflowFailure":
        from uv_fleet.core.errors import FleetDomainError

        if isinstance(error, FleetDomainError):
            return cls(code=error.code, kind=error.kind, retryable=error.retryable, stage=stage, message=str(error) or error.code)
        return cls(code="UNEXPECTED_WORKFLOW_FAILURE", kind=ErrorKind.INTERNAL, stage=stage, message=str(error) or error.__class__.__name__)


class WorkflowExecutionPlan(BaseModel):
    """Immutable executable snapshot captured when a workflow run begins."""

    name: str
    stop_on_attention: bool
    steps: list[WorkflowStep] = Field(min_length=1, max_length=20)
    definition_updated_at: AwareDatetime

    @classmethod
    def from_definition(cls, definition: WorkflowDefinition) -> "WorkflowExecutionPlan":
        return cls(
            name=definition.name,
            stop_on_attention=definition.stop_on_attention,
            steps=[step.model_copy(deep=True) for step in definition.steps],
            definition_updated_at=definition.updated_at,
        )


class WorkflowExecution(BaseModel):
    workflow_run_id: str
    workflow_id: str
    plan: WorkflowExecutionPlan
    status: WorkflowExecutionStatus
    step_index: int = Field(ge=0)
    fleet_run_ids: list[str] = Field(default_factory=list)
    state_revision: int = Field(default=0, ge=0)
    attention_count: int = Field(default=0, ge=0)
    failure: WorkflowFailure | None = None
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
        if capability_for(step.action, step.target).safety is not CommandSafety.READ_ONLY
    ]
    if unsafe:
        raise ValueError(
            "Watch mode only schedules read-only capabilities: " + ", ".join(unsafe)
        )
