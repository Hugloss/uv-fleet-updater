from __future__ import annotations

from tests.factories.runtime_safety import proven_runtime_safety

from pathlib import Path

import pytest

from tests.factories.operation_reports import make_operation_report
from tests.factories.repository_state import baseline_for
from uv_fleet.core.errors import RepositoryStateChanged
from uv_fleet.core.capability_registry import resolve_capability_intent
from uv_fleet.core.models.operation import OperationExecution
from uv_fleet.core.models.repository import RepositoryCatalogEntry, RepositoryIdentity
from uv_fleet.core.ports.capability_adapter import CapabilityExecutionRequest
from uv_fleet.core.vocabulary import (
    CommandSafety,
    EffectAttemptStatus,
    FleetRunEventType,
    FleetRunStatus,
    OperationAction,
)
from uv_fleet.core.vocabulary.fleet import FleetScope
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.direct_attempts import DirectOperationAttemptStore
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.fault_injection import FaultPoint, RaisingFaultInjector
from uv_fleet.runtime.journal import Journal
from uv_fleet.services.capability_executor import CapabilityExecutor
from uv_fleet.services.fleet_target_execution import FleetTargetExecution
from uv_fleet.services.run_recovery import FleetRunRecovery


class _Resolver:
    def __init__(self, adapter: object) -> None:
        self._adapter = adapter

    def resolve(self, _capability):
        return self._adapter


class _CountingAdapter:
    def __init__(self) -> None:
        self.calls = 0

    def execute(self, request: CapabilityExecutionRequest) -> OperationExecution:
        self.calls += 1
        report = make_operation_report(
            request.repository,
            request.action,
            fleet_run_id=request.fleet_run_id,
            operation_id=request.operation_id,
        )
        return OperationExecution(returncode=0, stdout="", stderr="", report=report)


class _MutateAfterDirectClaim:
    def __init__(self, repository: Path) -> None:
        self._repository = repository

    def hit(self, point: FaultPoint) -> None:
        if point is FaultPoint.AFTER_DIRECT_ATTEMPT_CLAIM:
            (self._repository / "pyproject.toml").write_text(
                "[project]\nname='changed-between-claim-and-effect'\n",
                encoding="utf-8",
            )


class _MutateAfterFleetClaim:
    def __init__(self, repository: Path) -> None:
        self._repository = repository

    def hit(self, point: FaultPoint) -> None:
        if point is FaultPoint.AFTER_REPOSITORY_CLAIMED:
            (self._repository / "pyproject.toml").write_text(
                "[project]\nname='changed-between-claim-and-effect'\n",
                encoding="utf-8",
            )


def _repository(tmp_path: Path) -> Path:
    repository = tmp_path / "repo"
    repository.mkdir()
    (repository / "pyproject.toml").write_text("[project]\nname='fixture'\n", encoding="utf-8")
    return repository


def test_direct_repository_change_after_claim_never_reaches_adapter(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    attempts = DirectOperationAttemptStore(database)
    execution = ExecutionCoordinator.for_database(database)
    repository = _repository(tmp_path)
    adapter = _CountingAdapter()
    executor = CapabilityExecutor(
        journal,
        execution,
        _Resolver(adapter),
        direct_attempts=attempts,
        runtime_safety=proven_runtime_safety(database),
        faults=_MutateAfterDirectClaim(repository),
    )

    with pytest.raises(RepositoryStateChanged):
        executor.run_direct(repository, OperationAction.UPDATE)

    attempt = attempts.all()[0]
    assert adapter.calls == 0
    assert attempt.status is EffectAttemptStatus.CONFIRMED_NOT_APPLIED
    assert attempt.retry_safe
    assert journal.operation(attempt.operation_id) is None


def test_direct_effect_started_is_the_only_crash_boundary_that_becomes_unknown(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    attempts = DirectOperationAttemptStore(database)
    execution = ExecutionCoordinator.for_database(database)
    repository = _repository(tmp_path)
    executor = CapabilityExecutor(
        journal,
        execution,
        _Resolver(_CountingAdapter()),
        direct_attempts=attempts,
        runtime_safety=proven_runtime_safety(database),
        faults=RaisingFaultInjector({FaultPoint.AFTER_DIRECT_EFFECT_STARTED}),
    )

    with pytest.raises(RuntimeError, match="AFTER_DIRECT_EFFECT_STARTED"):
        executor.run_direct(repository, OperationAction.UPDATE)

    attempt = attempts.all()[0]
    assert attempt.status is EffectAttemptStatus.OUTCOME_UNKNOWN
    assert attempt.quarantines_repository
    assert journal.operation(attempt.operation_id) is None


def test_direct_claimed_attempt_recovers_without_quarantine(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    attempts = DirectOperationAttemptStore(database)
    repository = _repository(tmp_path)
    attempt = attempts.begin(
        repository,
        OperationAction.UPDATE,
        target=None,
        safety=CommandSafety.WORKTREE_MUTATION,
        baseline=baseline_for(repository),
    )

    from uv_fleet.services.direct_attempt_recovery import DirectOperationAttemptRecovery

    DirectOperationAttemptRecovery(attempts, Journal(database)).recover()
    recovered = attempts.get(attempt.operation_id)
    assert recovered.status is EffectAttemptStatus.CONFIRMED_NOT_APPLIED
    assert recovered.retry_safe
    assert not recovered.quarantines_repository


def test_fleet_repository_change_after_claim_blocks_effect_start_and_adapter(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    execution = ExecutionCoordinator.for_database(database)
    repository = _repository(tmp_path)
    identity = RepositoryIdentity(name=repository.name, path=repository)
    entry = RepositoryCatalogEntry(repository=identity, scope=FleetScope.INCLUDED)
    journal.admit_run("fleet-fence", OperationAction.UPDATE, [identity])
    journal.start_run("fleet-fence")
    ticket = execution.reserve_fleet_with("fleet-fence", expected_durable_revision=database.durable_revision(), mutate=lambda _connection: None)[0]

    class ExecutorStub:
        calls = 0

        def run_fleet(self, *args, **kwargs):
            del args, kwargs
            self.calls += 1

    executor = ExecutorStub()
    target_execution = FleetTargetExecution(
        executor,  # type: ignore[arg-type]
        journal,
        faults=_MutateAfterFleetClaim(repository),
    )

    with execution.activate(ticket) as session, pytest.raises(RepositoryStateChanged):
        target_execution.execute(
            "fleet-fence",
            resolve_capability_intent(OperationAction.UPDATE),
            [entry],
            session,
            parallel_safe=False,
        )

    events = journal.run_events("fleet-fence").events
    assert executor.calls == 0
    assert [event.event_type for event in events] == [
        FleetRunEventType.RUN_ADMITTED,
        FleetRunEventType.RUN_STARTED,
        FleetRunEventType.REPOSITORY_CLAIMED,
    ]


def test_restart_after_claim_before_effect_is_retryable(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    repository = _repository(tmp_path)
    identity = RepositoryIdentity(name=repository.name, path=repository)
    journal.admit_run("fleet-pre-effect", OperationAction.UPDATE, [identity])
    journal.start_run("fleet-pre-effect")
    journal.claim_repository(
        "fleet-pre-effect",
        identity.repository_id,
        baseline=baseline_for(repository),
    )

    FleetRunRecovery(journal, ExecutionCoordinator.for_database(database)).recover()
    detail = journal.read_view().run_detail("fleet-pre-effect")

    assert detail is not None
    assert detail.run.status is FleetRunStatus.FAILED
    assert detail.run.failure is not None
    assert detail.run.failure.code == "RUN_INTERRUPTED_BY_RESTART"
    assert detail.run.failure.retryable
    assert detail.run.failure.attempts == []


def test_completion_requires_effect_start_not_only_claim(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    repository = _repository(tmp_path)
    identity = RepositoryIdentity(name=repository.name, path=repository)
    journal.admit_run("fleet-lineage", OperationAction.UPDATE, [identity])
    journal.start_run("fleet-lineage")
    operation_id = journal.claim_repository(
        "fleet-lineage",
        identity.repository_id,
        baseline=baseline_for(repository),
    )
    report = make_operation_report(
        repository,
        OperationAction.UPDATE,
        fleet_run_id="fleet-lineage",
        operation_id=operation_id,
    )

    with pytest.raises(Exception, match="cannot transition from CLAIMED to COMPLETED"):
        journal.commit_operation(report)

    assert journal.operation(operation_id) is None
