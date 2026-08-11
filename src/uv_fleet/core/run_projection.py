from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from uv_fleet.core.effect_attempts import require_effect_attempt_transition
from uv_fleet.core.errors import InvalidRunTransition, StateConflict
from uv_fleet.core.run_transitions import transition_for
from uv_fleet.core.vocabulary import EffectAttemptStatus, FleetRunEventType, FleetRunStatus, OperationAction, Verdict
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.models.run import (
    FleetRunEvent,
    FleetRunFailure,
    FleetRunProgress,
    FleetRunState,
    RepositoryAttemptReference,
)

OperationResolver = Callable[[str], OperationReport | None]


@dataclass(slots=True)
class _RunFold:
    fleet_run_id: str
    action: OperationAction
    target: OperationTarget | None
    accepted_at: datetime
    status: FleetRunStatus = FleetRunStatus.QUEUED
    targets: list[RepositoryIdentity] = field(default_factory=list)
    targets_captured: bool = True
    started_at: datetime | None = None
    cancel_requested_at: datetime | None = None
    finished_at: datetime | None = None
    failure: FleetRunFailure | None = None
    claimed_operations: dict[str, str] = field(default_factory=dict)
    effect_attempts: dict[str, EffectAttemptStatus] = field(default_factory=dict)
    completed_reports: list[OperationReport] = field(default_factory=list)

    @classmethod
    def from_admitted(cls, event: FleetRunEvent) -> "_RunFold":
        if event.event_type is not FleetRunEventType.RUN_ADMITTED or event.action is None or event.targets is None:
            raise InvalidRunTransition("Fleet run event stream must begin with RUN_ADMITTED carrying action and targets")
        return cls(
            fleet_run_id=event.fleet_run_id,
            action=event.action,
            target=event.target,
            accepted_at=event.generated_at,
            targets=list(event.targets),
        )

    def apply(self, event: FleetRunEvent, resolve_operation: OperationResolver) -> None:
        transition = transition_for(self.status, event.event_type)
        handlers = {
            FleetRunEventType.RUN_STARTED: self._start_run,
            FleetRunEventType.REPOSITORY_CLAIMED: self._claim_repository,
            FleetRunEventType.REPOSITORY_EFFECT_STARTED: self._start_repository_effect,
            FleetRunEventType.REPOSITORY_COMPLETED: self._complete_repository,
            FleetRunEventType.RUN_CANCEL_REQUESTED: self._request_cancel,
            FleetRunEventType.RUN_COMPLETED: self._complete_run,
            FleetRunEventType.RUN_CANCELLED: self._cancel_run,
            FleetRunEventType.RUN_FAILED: self._fail_run,
        }
        handlers[event.event_type](event, resolve_operation)
        if transition.next_status is not None:
            self.status = transition.next_status

    def _start_run(self, event: FleetRunEvent, _: OperationResolver) -> None:
        if not self.targets_captured:
            raise InvalidRunTransition("Fleet run targets must be captured before execution starts")
        self.started_at = event.generated_at

    def _claim_repository(self, event: FleetRunEvent, _: OperationResolver) -> None:
        assert event.repository_id is not None
        assert event.operation_id is not None
        assert event.baseline is not None
        repository_id = event.repository_id
        self._target(repository_id)
        if repository_id in self.effect_attempts:
            raise InvalidRunTransition(f"Repository already claimed in fleet run: {repository_id}")
        self.effect_attempts[repository_id] = EffectAttemptStatus.CLAIMED
        self.claimed_operations[repository_id] = event.operation_id

    def _start_repository_effect(self, event: FleetRunEvent, _: OperationResolver) -> None:
        assert event.repository_id is not None
        assert event.operation_id is not None
        repository_id = event.repository_id
        current = self.effect_attempts.get(repository_id)
        if current is None:
            raise InvalidRunTransition(f"Repository effect start has no durable claim: {repository_id}")
        if self.claimed_operations[repository_id] != event.operation_id:
            raise InvalidRunTransition("Repository effect operation_id does not match its durable claim")
        self._transition_effect(repository_id, current, EffectAttemptStatus.EFFECT_STARTED)

    def _complete_repository(self, event: FleetRunEvent, resolve_operation: OperationResolver) -> None:
        assert event.operation_id is not None
        report = resolve_operation(event.operation_id)
        if report is None:
            raise InvalidRunTransition(f"Fleet event references unknown operation: {event.operation_id}")
        self._validate_report(report)
        repository_id = report.repository.repository_id
        current = self.effect_attempts.get(repository_id)
        if current is None:
            raise InvalidRunTransition(f"Repository completion has no durable claim: {repository_id}")
        if self.claimed_operations[repository_id] != event.operation_id:
            raise InvalidRunTransition(
                "Repository completion operation_id does not match its durable claim"
            )
        if any(item.provenance.operation_id == event.operation_id for item in self.completed_reports):
            raise InvalidRunTransition(f"Operation already recorded in fleet run: {event.operation_id}")
        self._transition_effect(repository_id, current, EffectAttemptStatus.COMPLETED)
        self.completed_reports.append(report)

    def _transition_effect(
        self,
        repository_id: str,
        current: EffectAttemptStatus,
        target: EffectAttemptStatus,
    ) -> None:
        try:
            require_effect_attempt_transition(current, target)
        except StateConflict as exc:
            raise InvalidRunTransition(str(exc)) from exc
        self.effect_attempts[repository_id] = target

    def _request_cancel(self, event: FleetRunEvent, _: OperationResolver) -> None:
        self.cancel_requested_at = event.generated_at

    def _complete_run(self, event: FleetRunEvent, _: OperationResolver) -> None:
        completed = sum(status is EffectAttemptStatus.COMPLETED for status in self.effect_attempts.values())
        if completed != len(self.targets):
            raise InvalidRunTransition("Fleet run cannot complete before every captured target completes")
        self.finished_at = event.generated_at

    def _cancel_run(self, event: FleetRunEvent, _: OperationResolver) -> None:
        if self.cancel_requested_at is None:
            self.cancel_requested_at = event.generated_at
        self.finished_at = event.generated_at

    def _fail_run(self, event: FleetRunEvent, _: OperationResolver) -> None:
        assert event.failure is not None
        self.finished_at = event.generated_at
        self.failure = event.failure

    def _target(self, repository_id: str) -> RepositoryIdentity:
        match = next((target for target in self.targets if target.repository_id == repository_id), None)
        if match is None:
            raise InvalidRunTransition(f"Repository is not a captured fleet target: {repository_id}")
        return match

    def _validate_report(self, report: OperationReport) -> None:
        if report.provenance.fleet_run_id != self.fleet_run_id:
            raise InvalidRunTransition("Operation report fleet_run_id does not match the owning fleet run")
        if report.action is not self.action:
            raise InvalidRunTransition("Operation report action does not match the owning fleet run")
        if report.target != self.target:
            raise InvalidRunTransition("Operation report target does not match the owning fleet run")
        target = self._target(report.repository.repository_id)
        if report.repository != target:
            raise InvalidRunTransition("Operation report repository identity must match the captured target exactly")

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
            failure=self.failure.model_copy(deep=True) if self.failure is not None else None,
        )


def project_fleet_run(
    events: list[FleetRunEvent],
    resolve_operation: OperationResolver,
) -> FleetRunState:
    """Fold immutable lifecycle events into the only supported FleetRunState projection."""
    if not events:
        raise InvalidRunTransition("Fleet run event stream cannot be empty")
    first = events[0]
    fold = _RunFold.from_admitted(first)
    previous_time = first.generated_at
    for expected_sequence, event in enumerate(events, start=1):
        if event.sequence != expected_sequence:
            raise InvalidRunTransition("Fleet run event sequences must be contiguous and start at 1")
        if event.fleet_run_id != fold.fleet_run_id:
            raise InvalidRunTransition("Fleet run event stream cannot mix fleet_run_id values")
        if event.generated_at < previous_time:
            raise InvalidRunTransition("Fleet run event timestamps must be nondecreasing")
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


def open_repository_attempts(events: list[FleetRunEvent]) -> list[RepositoryAttemptReference]:
    """Return effect-started attempts without canonical completion using the shared lifecycle."""
    claims: dict[str, RepositoryAttemptReference] = {}
    statuses: dict[str, EffectAttemptStatus] = {}
    for event in events:
        if event.event_type is FleetRunEventType.REPOSITORY_CLAIMED:
            assert event.repository_id is not None
            assert event.operation_id is not None
            assert event.baseline is not None
            claims[event.operation_id] = RepositoryAttemptReference(
                repository_id=event.repository_id,
                operation_id=event.operation_id,
                baseline=event.baseline,
            )
            statuses[event.operation_id] = EffectAttemptStatus.CLAIMED
        elif event.event_type is FleetRunEventType.REPOSITORY_EFFECT_STARTED:
            assert event.operation_id is not None
            current = statuses.get(event.operation_id)
            if current is not None:
                require_effect_attempt_transition(current, EffectAttemptStatus.EFFECT_STARTED)
                statuses[event.operation_id] = EffectAttemptStatus.EFFECT_STARTED
        elif event.event_type is FleetRunEventType.REPOSITORY_COMPLETED:
            assert event.operation_id is not None
            current = statuses.get(event.operation_id)
            if current is not None:
                require_effect_attempt_transition(current, EffectAttemptStatus.COMPLETED)
                statuses[event.operation_id] = EffectAttemptStatus.COMPLETED
    return [
        claims[operation_id]
        for operation_id, status in statuses.items()
        if status is EffectAttemptStatus.EFFECT_STARTED and operation_id in claims
    ]
