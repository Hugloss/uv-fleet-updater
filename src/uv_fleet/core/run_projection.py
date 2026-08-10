from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from uv_fleet.core.models.enums import FleetRunEventType, FleetRunStatus, OperationAction, Verdict
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.models.run import FleetRunEvent, FleetRunProgress, FleetRunState

OperationResolver = Callable[[str], OperationReport | None]


@dataclass(slots=True)
class _RunFold:
    fleet_run_id: str
    action: OperationAction
    target: OperationTarget | None
    accepted_at: datetime
    status: FleetRunStatus = FleetRunStatus.QUEUED
    targets: list[RepositoryIdentity] = field(default_factory=list)
    targets_captured: bool = False
    started_at: datetime | None = None
    cancel_requested_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None
    started_repositories: set[str] = field(default_factory=set)
    completed_repositories: set[str] = field(default_factory=set)
    completed_reports: list[OperationReport] = field(default_factory=list)

    @classmethod
    def from_queued(cls, event: FleetRunEvent) -> "_RunFold":
        if event.event_type is not FleetRunEventType.RUN_QUEUED or event.action is None:
            raise ValueError("Fleet run event stream must begin with RUN_QUEUED carrying action")
        return cls(
            fleet_run_id=event.fleet_run_id,
            action=event.action,
            target=event.target,
            accepted_at=event.generated_at,
        )

    def apply(self, event: FleetRunEvent, resolve_operation: OperationResolver) -> None:
        if self.status.terminal:
            raise ValueError("Fleet run event stream cannot continue after a terminal event")
        handlers = {
            FleetRunEventType.TARGETS_CAPTURED: self._capture_targets,
            FleetRunEventType.RUN_STARTED: self._start_run,
            FleetRunEventType.REPOSITORY_STARTED: self._start_repository,
            FleetRunEventType.REPOSITORY_COMPLETED: self._complete_repository,
            FleetRunEventType.RUN_CANCEL_REQUESTED: self._request_cancel,
            FleetRunEventType.RUN_COMPLETED: self._complete_run,
            FleetRunEventType.RUN_CANCELLED: self._cancel_run,
            FleetRunEventType.RUN_FAILED: self._fail_run,
        }
        if event.event_type is FleetRunEventType.RUN_QUEUED:
            raise ValueError("Fleet run event stream can contain only one RUN_QUEUED event")
        handlers[event.event_type](event, resolve_operation)

    def _capture_targets(self, event: FleetRunEvent, _: OperationResolver) -> None:
        if self.status is not FleetRunStatus.QUEUED or self.targets_captured:
            raise ValueError("Fleet run targets can be captured exactly once while queued")
        assert event.targets is not None
        self.targets = list(event.targets)
        self.targets_captured = True

    def _start_run(self, event: FleetRunEvent, _: OperationResolver) -> None:
        if self.status is not FleetRunStatus.QUEUED:
            raise ValueError("Only queued fleet runs can start")
        if not self.targets_captured:
            raise ValueError("Fleet run targets must be captured before execution starts")
        self.status = FleetRunStatus.RUNNING
        self.started_at = event.generated_at

    def _start_repository(self, event: FleetRunEvent, _: OperationResolver) -> None:
        self._require_running()
        assert event.repository_id is not None
        repository_id = event.repository_id
        self._target(repository_id)
        if repository_id in self.started_repositories:
            raise ValueError(f"Repository already started in fleet run: {repository_id}")
        self.started_repositories.add(repository_id)

    def _complete_repository(self, event: FleetRunEvent, resolve_operation: OperationResolver) -> None:
        self._require_executing()
        assert event.operation_id is not None
        report = resolve_operation(event.operation_id)
        if report is None:
            raise ValueError(f"Fleet event references unknown operation: {event.operation_id}")
        self._validate_report(report)
        repository_id = report.repository.repository_id
        if repository_id not in self.started_repositories:
            raise ValueError(f"Repository completion has no matching start event: {repository_id}")
        if repository_id in self.completed_repositories:
            raise ValueError(f"Repository already completed in fleet run: {repository_id}")
        if any(item.provenance.operation_id == event.operation_id for item in self.completed_reports):
            raise ValueError(f"Operation already recorded in fleet run: {event.operation_id}")
        self.completed_repositories.add(repository_id)
        self.completed_reports.append(report)

    def _request_cancel(self, event: FleetRunEvent, _: OperationResolver) -> None:
        if not self.status.can_request_cancel:
            raise ValueError("Only queued or running fleet runs can request cancellation")
        self.status = FleetRunStatus.CANCELLING
        self.cancel_requested_at = event.generated_at

    def _complete_run(self, event: FleetRunEvent, _: OperationResolver) -> None:
        self._require_running()
        if len(self.completed_repositories) != len(self.targets):
            raise ValueError("Fleet run cannot complete before every captured target completes")
        self.status = FleetRunStatus.COMPLETED
        self.finished_at = event.generated_at

    def _cancel_run(self, event: FleetRunEvent, _: OperationResolver) -> None:
        if self.status is not FleetRunStatus.CANCELLING:
            raise ValueError("Fleet run can be cancelled only after cancellation is requested")
        self.status = FleetRunStatus.CANCELLED
        self.finished_at = event.generated_at

    def _fail_run(self, event: FleetRunEvent, _: OperationResolver) -> None:
        assert event.error is not None
        self.status = FleetRunStatus.FAILED
        self.finished_at = event.generated_at
        self.error = event.error

    def _require_running(self) -> None:
        if self.status is not FleetRunStatus.RUNNING:
            raise ValueError("Repository events require a running fleet run")

    def _require_executing(self) -> None:
        if not self.status.accepts_repository_completion:
            raise ValueError("Repository completion requires a running or cancelling fleet run")

    def _target(self, repository_id: str) -> RepositoryIdentity:
        match = next((target for target in self.targets if target.repository_id == repository_id), None)
        if match is None:
            raise ValueError(f"Repository is not a captured fleet target: {repository_id}")
        return match

    def _validate_report(self, report: OperationReport) -> None:
        if report.provenance.fleet_run_id != self.fleet_run_id:
            raise ValueError("Operation report fleet_run_id does not match the owning fleet run")
        if report.action is not self.action:
            raise ValueError("Operation report action does not match the owning fleet run")
        if report.target != self.target:
            raise ValueError("Operation report target does not match the owning fleet run")
        target = self._target(report.repository.repository_id)
        if report.repository != target:
            raise ValueError("Operation report repository identity must match the captured target exactly")

    def state(self) -> FleetRunState:
        attention = sum(report.repository_verdict.needs_attention for report in self.completed_reports)
        failed = sum(report.repository_verdict is Verdict.FAILED for report in self.completed_reports)
        completed = len(self.completed_reports)
        return FleetRunState(
            fleet_run_id=self.fleet_run_id,
            action=self.action,
            target=self.target,
            status=self.status,
            targets=self.targets,
            accepted_at=self.accepted_at,
            started_at=self.started_at,
            cancel_requested_at=self.cancel_requested_at,
            finished_at=self.finished_at,
            progress=FleetRunProgress(
                total=len(self.targets),
                completed=completed,
                succeeded=completed - attention,
                failed=failed,
                needs_attention=attention,
            ),
            error=self.error,
        )


def project_fleet_run(
    events: list[FleetRunEvent],
    resolve_operation: OperationResolver,
) -> FleetRunState:
    """Fold immutable lifecycle events into the only supported FleetRunState projection."""
    if not events:
        raise ValueError("Fleet run event stream cannot be empty")
    first = events[0]
    fold = _RunFold.from_queued(first)
    previous_time = first.generated_at
    for expected_sequence, event in enumerate(events, start=1):
        if event.sequence != expected_sequence:
            raise ValueError("Fleet run event sequences must be contiguous and start at 1")
        if event.fleet_run_id != fold.fleet_run_id:
            raise ValueError("Fleet run event stream cannot mix fleet_run_id values")
        if event.generated_at < previous_time:
            raise ValueError("Fleet run event timestamps must be nondecreasing")
        if expected_sequence > 1:
            fold.apply(event, resolve_operation)
        previous_time = event.generated_at
    return fold.state()


def completed_operation_ids(events: list[FleetRunEvent]) -> list[str]:
    """Project accepted operation references from completion events in event order."""
    return [
        event.operation_id
        for event in events
        if event.event_type is FleetRunEventType.REPOSITORY_COMPLETED and event.operation_id is not None
    ]
