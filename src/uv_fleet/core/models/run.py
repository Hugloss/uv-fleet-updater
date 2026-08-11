from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, Field, computed_field, model_validator

from uv_fleet.core.errors import ErrorKind, FleetDomainError
from uv_fleet.core.vocabulary import (
    FleetRunEventType,
    FleetRunFailureStage,
    FleetRunOutcome,
    FleetRunStatus,
    OperationAction,
    Verdict,
)
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.provenance import RepositoryStateFingerprint
from uv_fleet.core.models.reconciliation import RepositoryReconciliation
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.capability_registry import validate_operation_intent
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.time import utc_now


class FleetRunProgress(BaseModel):
    total: int
    completed: int
    succeeded: int
    failed: int
    needs_attention: int = 0

    @model_validator(mode="after")
    def validate_counts(self) -> "FleetRunProgress":
        values = (self.total, self.completed, self.succeeded, self.failed, self.needs_attention)
        if any(value < 0 for value in values):
            raise ValueError("Fleet progress counts cannot be negative")
        if self.completed > self.total:
            raise ValueError("Fleet progress completed cannot exceed total targets")
        if self.succeeded + self.needs_attention != self.completed:
            raise ValueError("Fleet progress completed must equal succeeded + needs_attention")
        if self.failed > self.needs_attention:
            raise ValueError("Fleet progress failed cannot exceed needs_attention")
        return self


class RepositoryAttemptReference(BaseModel):
    """Durable identity and evidence for one repository attempt needing recovery inspection."""

    repository_id: str = Field(min_length=1)
    operation_id: str = Field(min_length=1)
    baseline: RepositoryStateFingerprint
    reconciliation: RepositoryReconciliation | None = None


class FleetRunFailure(BaseModel):
    """Structured durable failure fact for asynchronous fleet-run terminalization."""

    code: str = Field(min_length=1)
    kind: ErrorKind
    retryable: bool = False
    stage: FleetRunFailureStage
    message: str = Field(min_length=1)
    attempts: list[RepositoryAttemptReference] = Field(default_factory=list)

    @classmethod
    def from_exception(
        cls,
        error: BaseException,
        *,
        stage: FleetRunFailureStage,
    ) -> "FleetRunFailure":
        if isinstance(error, FleetDomainError):
            return cls(
                code=error.code,
                kind=error.kind,
                retryable=error.retryable,
                stage=stage,
                message=str(error) or error.code,
            )
        return cls(
            code="UNEXPECTED_RUN_FAILURE",
            kind=ErrorKind.INTERNAL,
            retryable=False,
            stage=stage,
            message=str(error) or error.__class__.__name__,
        )

    @classmethod
    def recovery(cls, message: str) -> "FleetRunFailure":
        return cls(
            code="RUN_INTERRUPTED_BY_RESTART",
            kind=ErrorKind.CONFLICT,
            retryable=True,
            stage=FleetRunFailureStage.RECOVERY,
            message=message,
        )

    @classmethod
    def uncertain_repository_effects(
        cls,
        attempts: list[RepositoryAttemptReference],
    ) -> "FleetRunFailure":
        count = len(attempts)
        noun = "attempt" if count == 1 else "attempts"
        return cls(
            code="REPOSITORY_EFFECT_OUTCOME_UNKNOWN",
            kind=ErrorKind.CONFLICT,
            retryable=False,
            stage=FleetRunFailureStage.RECOVERY,
            message=(
                f"Application restarted with {count} repository {noun} that started but did not "
                "durably commit a result; automatic replay is blocked until the repositories are inspected"
            ),
            attempts=attempts,
        )

    @classmethod
    def partial_recovery(cls, *, completed: int, total: int) -> "FleetRunFailure":
        return cls(
            code="RUN_PARTIALLY_COMMITTED_BY_RESTART",
            kind=ErrorKind.CONFLICT,
            retryable=False,
            stage=FleetRunFailureStage.RECOVERY,
            message=(
                f"Application restarted after {completed} of {total} repository operations were "
                "durably committed; automatic whole-run replay is blocked to avoid repeating effects"
            ),
        )

    @classmethod
    def confirmed_not_applied(
        cls,
        attempts: list[RepositoryAttemptReference],
    ) -> "FleetRunFailure":
        return cls(
            code="REPOSITORY_EFFECT_CONFIRMED_NOT_APPLIED",
            kind=ErrorKind.CONFLICT,
            retryable=True,
            stage=FleetRunFailureStage.RECOVERY,
            message=(
                "Restart reconciliation confirmed that the interrupted repository effect was not "
                "applied; a replacement run may be started safely"
            ),
            attempts=attempts,
        )


class FleetRunState(BaseModel):
    """Read model projected from one canonical fleet-run event stream."""

    fleet_run_id: str
    action: OperationAction
    target: OperationTarget | None = None
    status: FleetRunStatus
    targets: list[RepositoryIdentity]
    accepted_at: AwareDatetime
    started_at: AwareDatetime | None = None
    cancel_requested_at: AwareDatetime | None = None
    finished_at: AwareDatetime | None = None
    progress: FleetRunProgress
    failure: FleetRunFailure | None = None

    @model_validator(mode="after")
    def validate_target_action(self) -> "FleetRunState":
        validate_operation_intent(self.action, self.target)
        return self

    @model_validator(mode="after")
    def validate_time_order(self) -> "FleetRunState":
        if self.started_at is not None and self.started_at < self.accepted_at:
            raise ValueError("Fleet started_at cannot precede accepted_at")
        lower = self.started_at or self.accepted_at
        if self.cancel_requested_at is not None and self.cancel_requested_at < lower:
            raise ValueError("Fleet cancel_requested_at cannot precede accepted/started time")
        terminal_lower = self.cancel_requested_at or lower
        if self.finished_at is not None and self.finished_at < terminal_lower:
            raise ValueError("Fleet finished_at cannot precede accepted/started/cancel time")
        return self

    @model_validator(mode="after")
    def validate_status_projection(self) -> "FleetRunState":
        if self.status is FleetRunStatus.QUEUED:
            if any((self.started_at, self.cancel_requested_at, self.finished_at, self.failure)):
                raise ValueError("Queued fleet run state cannot contain lifecycle terminal fields")
            if self.progress.completed != 0:
                raise ValueError("Queued fleet run state cannot contain completed work")
        elif self.status is FleetRunStatus.RUNNING:
            if self.started_at is None or any((self.cancel_requested_at, self.finished_at, self.failure)):
                raise ValueError("Running fleet run state requires started_at only")
        elif self.status is FleetRunStatus.CANCELLING:
            if self.cancel_requested_at is None:
                raise ValueError("Cancelling fleet run state requires a cancellation timestamp")
            if self.finished_at is not None or self.failure is not None:
                raise ValueError("Cancelling fleet run state cannot be terminal or failed")
        elif self.status is FleetRunStatus.COMPLETED:
            if self.started_at is None or self.finished_at is None or self.failure is not None:
                raise ValueError("Completed fleet run state requires start/finish and no error")
            if self.cancel_requested_at is not None:
                raise ValueError("Completed fleet run state cannot contain a cancellation request")
            if self.progress.completed != self.progress.total:
                raise ValueError("Completed fleet run state requires every target to complete")
        elif self.status is FleetRunStatus.CANCELLED:
            if self.cancel_requested_at is None or self.finished_at is None:
                raise ValueError("Cancelled fleet run state requires cancel/finish timestamps")
            if self.failure is not None:
                raise ValueError("Cancelled fleet run state cannot contain an error")
        elif self.finished_at is None or self.failure is None:
            raise ValueError("Failed fleet run state requires finished_at and error")
        return self

    @model_validator(mode="after")
    def validate_target_progress_lineage(self) -> "FleetRunState":
        repository_ids = [target.repository_id for target in self.targets]
        if len(repository_ids) != len(set(repository_ids)):
            raise ValueError("Fleet run targets must contain unique repository identities")
        if self.progress.total != len(self.targets):
            raise ValueError("Fleet progress total must be derived from the immutable target list")
        return self


def fleet_run_outcome(run: FleetRunState) -> FleetRunOutcome:
    """Derive one canonical run outcome from projected lifecycle/progress facts."""
    if run.status is FleetRunStatus.FAILED:
        return FleetRunOutcome.FAILED
    if run.status is FleetRunStatus.CANCELLED:
        return FleetRunOutcome.CANCELLED
    if not run.status.terminal:
        return FleetRunOutcome.IN_PROGRESS
    if run.progress.needs_attention > 0:
        return FleetRunOutcome.ATTENTION_REQUIRED
    return FleetRunOutcome.SUCCESS


class FleetRunDetail(BaseModel):
    run: FleetRunState
    operations: list[OperationReport] = Field(default_factory=list)

    @computed_field
    @property
    def outcome(self) -> FleetRunOutcome:
        return fleet_run_outcome(self.run)

    @model_validator(mode="after")
    def validate_operation_lineage(self) -> "FleetRunDetail":
        operation_ids = [report.provenance.operation_id for report in self.operations]
        if len(operation_ids) != len(set(operation_ids)):
            raise ValueError("Fleet run detail operation IDs must be unique")
        repository_ids = [report.repository.repository_id for report in self.operations]
        if len(repository_ids) != len(set(repository_ids)):
            raise ValueError("Fleet run detail can contain at most one operation per target")
        target_ids = {target.repository_id for target in self.run.targets}
        for report in self.operations:
            if report.provenance.fleet_run_id != self.run.fleet_run_id:
                raise ValueError("Fleet run detail operation fleet_run_id must match its run")
            if report.action is not self.run.action:
                raise ValueError("Fleet run detail operation action must match its run")
            if report.target != self.run.target:
                raise ValueError("Fleet run detail operation target must match its run")
            if report.repository.repository_id not in target_ids:
                raise ValueError("Fleet run detail operation must belong to a captured target")
        if len(self.operations) != self.run.progress.completed:
            raise ValueError("Fleet run detail operations must equal completed progress")
        attention = sum(report.repository_verdict.needs_attention for report in self.operations)
        failed = sum(report.repository_verdict is Verdict.FAILED for report in self.operations)
        if self.run.progress.needs_attention != attention:
            raise ValueError("Fleet run detail attention progress must match accepted operation verdicts")
        if self.run.progress.failed != failed:
            raise ValueError("Fleet run detail failed progress must match accepted operation verdicts")
        if self.run.progress.succeeded != len(self.operations) - attention:
            raise ValueError("Fleet run detail succeeded progress must match accepted operation verdicts")
        return self


class FleetRunHistoryItem(BaseModel):
    """Compact durable-history projection; full operation reports stay in FleetRunDetail."""

    admitted_revision: int = Field(ge=1)
    run: FleetRunState

    @computed_field
    @property
    def outcome(self) -> FleetRunOutcome:
        return fleet_run_outcome(self.run)


class FleetRunHistoryPage(BaseModel):
    """Newest-first page over immutable fleet-run history."""

    journal_revision: int = Field(ge=0)
    items: list[FleetRunHistoryItem]
    next_before_revision: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_history_order(self) -> "FleetRunHistoryPage":
        revisions = [item.admitted_revision for item in self.items]
        if revisions != sorted(revisions, reverse=True) or len(revisions) != len(set(revisions)):
            raise ValueError("Fleet run history items must have unique descending queued revisions")
        if any(revision > self.journal_revision for revision in revisions):
            raise ValueError("Fleet run history cannot reference a future journal revision")
        if self.next_before_revision is not None:
            if not revisions or self.next_before_revision != revisions[-1]:
                raise ValueError("Fleet run history cursor must equal the oldest returned revision")
        return self


class FleetRunEvent(BaseModel):
    """One immutable lifecycle fact. Event-specific payload is strictly validated."""

    sequence: int = Field(ge=1)
    fleet_run_id: str
    event_type: FleetRunEventType
    generated_at: AwareDatetime = Field(default_factory=utc_now)
    action: OperationAction | None = None
    target: OperationTarget | None = None
    targets: list[RepositoryIdentity] | None = None
    repository_id: str | None = None
    operation_id: str | None = None
    baseline: RepositoryStateFingerprint | None = None
    failure: FleetRunFailure | None = None

    @model_validator(mode="after")
    def validate_event_payload(self) -> "FleetRunEvent":
        present = {
            "action": self.action is not None,
            "target": self.target is not None,
            "targets": self.targets is not None,
            "repository_id": self.repository_id is not None,
            "operation_id": self.operation_id is not None,
            "baseline": self.baseline is not None,
            "failure": self.failure is not None,
        }
        required = {
            FleetRunEventType.RUN_ADMITTED: {"action", "targets"} | ({"target"} if self.target is not None else set()),
            FleetRunEventType.RUN_STARTED: set(),
            FleetRunEventType.REPOSITORY_CLAIMED: {"repository_id", "operation_id", "baseline"},
            FleetRunEventType.REPOSITORY_EFFECT_STARTED: {"repository_id", "operation_id"},
            FleetRunEventType.REPOSITORY_COMPLETED: {"operation_id"},
            FleetRunEventType.RUN_CANCEL_REQUESTED: set(),
            FleetRunEventType.RUN_COMPLETED: set(),
            FleetRunEventType.RUN_CANCELLED: set(),
            FleetRunEventType.RUN_FAILED: {"failure"},
        }[self.event_type]
        actual = {name for name, exists in present.items() if exists}
        if actual != required:
            raise ValueError(
                f"{self.event_type.value} event payload must contain exactly {sorted(required)}"
            )
        if self.event_type is FleetRunEventType.RUN_ADMITTED and self.action is not None:
            validate_operation_intent(self.action, self.target)
        if self.targets is not None:
            ids = [target.repository_id for target in self.targets]
            if len(ids) != len(set(ids)):
                raise ValueError("RUN_ADMITTED event targets must be unique")
        return self


class FleetRunEventBatch(BaseModel):
    run: FleetRunState
    events: list[FleetRunEvent]
    next_sequence: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_batch_lineage(self) -> "FleetRunEventBatch":
        sequences = [event.sequence for event in self.events]
        if sequences != sorted(sequences) or len(sequences) != len(set(sequences)):
            raise ValueError("Fleet event batches must contain unique ascending sequences")
        if any(event.fleet_run_id != self.run.fleet_run_id for event in self.events):
            raise ValueError("Fleet event batch events must belong to its projected run")
        if sequences and self.next_sequence < sequences[-1]:
            raise ValueError("Fleet event batch next_sequence cannot precede returned events")
        return self
