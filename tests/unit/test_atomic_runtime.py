from __future__ import annotations

from tests.factories.runtime_safety import proven_runtime_safety

import time
from pathlib import Path
from threading import Event

import pytest

from tests.factories.repository_state import baseline_for
from tests.factories.operation_reports import make_operation_report
from uv_fleet.core.errors import DirectEffectQuarantined, OperationNotFound, RuntimeQuiescing, StateConflict
from uv_fleet.core.models.operation import OperationExecution
from uv_fleet.core.ports.capability_adapter import CapabilityExecutionRequest
from uv_fleet.core.vocabulary import CommandSafety, EffectAttemptStatus, OperationAction
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.direct_attempts import DirectOperationAttemptStore
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.execution.run_supervisor import RunExecutionSupervisor, RunSupervisorState
from uv_fleet.runtime.journal import Journal
from uv_fleet.services.capability_executor import CapabilityExecutor
from uv_fleet.services.direct_attempt_recovery import DirectOperationAttemptRecovery


class _FixedResolver:
    def __init__(self, adapter: object) -> None:
        self._adapter = adapter

    def resolve(self, _capability):
        return self._adapter


class _CapturingAdapter:
    def __init__(self) -> None:
        self.operation_ids: list[str | None] = []

    def execute(self, request: CapabilityExecutionRequest) -> OperationExecution:
        self.operation_ids.append(request.operation_id)
        report = make_operation_report(
            request.repository,
            request.action,
            fleet_run_id=None,
            operation_id=request.operation_id,
        )
        return OperationExecution(returncode=0, stdout="", stderr="", report=report)


def test_supervisor_quiesce_preserves_already_queued_work() -> None:
    supervisor = RunExecutionSupervisor(max_active_runs=1)
    first_entered = Event()
    release_first = Event()
    second_finished = Event()

    def first() -> None:
        first_entered.set()
        release_first.wait(timeout=2)

    supervisor.submit("run-1", first)
    assert first_entered.wait(timeout=2)
    supervisor.submit("run-2", second_finished.set)
    supervisor.quiesce()

    with pytest.raises(RuntimeQuiescing):
        supervisor.submit("run-3", lambda: None)

    release_first.set()
    supervisor.shutdown(wait=True)
    assert second_finished.is_set()
    assert supervisor.state is RunSupervisorState.CLOSED


def test_direct_attempt_recovery_quarantines_unknown_mutating_effect(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    attempts = DirectOperationAttemptStore(database)
    journal = Journal(database)
    repository = tmp_path / "repo"
    repository.mkdir()

    attempt = attempts.begin(
        repository,
        OperationAction.UPDATE,
        target=None,
        safety=CommandSafety.WORKTREE_MUTATION,
        baseline=baseline_for(repository),
    )
    attempts.start_effect(attempt.operation_id)
    (repository / "pyproject.toml").write_text("[project]\nname='changed'\n", encoding="utf-8")
    DirectOperationAttemptRecovery(attempts, journal).recover()

    recovered = attempts.get(attempt.operation_id)
    assert recovered.status is EffectAttemptStatus.PARTIALLY_APPLIED
    assert recovered.quarantines_repository
    with pytest.raises(DirectEffectQuarantined):
        attempts.begin(
            repository,
            OperationAction.UPDATE,
            target=None,
            safety=CommandSafety.WORKTREE_MUTATION,
            baseline=baseline_for(repository),
        )

    # Read-only inspection remains possible while replacement effects are quarantined.
    inspection = attempts.begin(
        repository,
        OperationAction.PLAN,
        target=None,
        safety=CommandSafety.READ_ONLY,
        baseline=baseline_for(repository),
    )
    attempts.start_effect(inspection.operation_id)
    attempts.complete(inspection.operation_id)

    attempts.acknowledge(attempt.operation_id, note="Repository inspected manually")
    replacement = attempts.begin(
        repository,
        OperationAction.UPDATE,
        target=None,
        safety=CommandSafety.WORKTREE_MUTATION,
        baseline=baseline_for(repository),
    )
    assert replacement.status is EffectAttemptStatus.CLAIMED


def test_direct_attempt_recovery_self_heals_when_report_was_committed(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    attempts = DirectOperationAttemptStore(database)
    journal = Journal(database)
    repository = tmp_path / "repo"
    repository.mkdir()
    attempt = attempts.begin(
        repository,
        OperationAction.UPDATE,
        target=None,
        safety=CommandSafety.WORKTREE_MUTATION,
        baseline=baseline_for(repository),
    )
    attempts.start_effect(attempt.operation_id)
    journal.commit_operation(
        make_operation_report(
            repository,
            OperationAction.UPDATE,
            fleet_run_id=None,
            operation_id=attempt.operation_id,
        )
    )

    DirectOperationAttemptRecovery(attempts, journal).recover()
    assert attempts.get(attempt.operation_id).status is EffectAttemptStatus.COMPLETED
    assert attempts.unresolved() == []


def test_direct_executor_uses_pre_effect_attempt_identity_and_completes_it(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    attempts = DirectOperationAttemptStore(database)
    execution = ExecutionCoordinator.for_database(database)
    adapter = _CapturingAdapter()
    executor = CapabilityExecutor(
        journal,
        execution,
        _FixedResolver(adapter),
        direct_attempts=attempts,
        runtime_safety=proven_runtime_safety(database),
    )
    repository = tmp_path / "repo"
    repository.mkdir()

    result = executor.run_direct(repository, OperationAction.UPDATE)

    operation_id = result.report.provenance.operation_id
    assert adapter.operation_ids == [operation_id]
    attempt = attempts.get(operation_id)
    assert attempt.status is EffectAttemptStatus.COMPLETED
    assert journal.require_operation(operation_id) == result.report


def test_supervisor_shutdown_does_not_cancel_pending_future() -> None:
    supervisor = RunExecutionSupervisor(max_active_runs=1)
    entered = Event()
    release = Event()
    pending_ran = Event()

    supervisor.submit("active", lambda: (entered.set(), release.wait(timeout=2)))
    assert entered.wait(timeout=2)
    supervisor.submit("pending", pending_ran.set)
    supervisor.quiesce()
    release.set()
    supervisor.shutdown(wait=True)

    assert pending_ran.is_set()


class _CancellableRunner:
    def run(
        self,
        repository: Path,
        action: OperationAction,
        *,
        fleet_run_id: str | None = None,
        cancel_requested=None,
    ) -> OperationExecution:
        assert cancel_requested is not None
        deadline = time.monotonic() + 2
        while not cancel_requested() and time.monotonic() < deadline:
            time.sleep(0.01)
        if cancel_requested():
            from uv_fleet.engine.errors import OperationCancelledError

            raise OperationCancelledError("shutdown cancellation observed")
        raise RuntimeError("shutdown cancellation was not observed")


def _make_repository(root: Path, name: str) -> None:
    repository = root / name
    repository.mkdir(parents=True)
    (repository / "pyproject.toml").write_text("[project]\nname='x'\nversion='0.1.0'\n")
    (repository / ".git").mkdir()


def test_quiesced_manager_cancels_active_run_and_releases_lease(tmp_path: Path) -> None:
    from tests.factories.runtime_stack import fleet_stack
    from uv_fleet.core.models.run import FleetRunStatus
    from uv_fleet.runtime.state import LocalState

    root = tmp_path / "repos"
    _make_repository(root, "a")
    database = LocalDatabase(tmp_path / "state.db")
    state = LocalState(database)
    state.add_location(root)
    _, manager, _, execution = fleet_stack(state, _CancellableRunner())

    started = manager.start(OperationAction.INIT)
    deadline = time.monotonic() + 2
    detail = manager.get(started.fleet_run_id)
    while detail.run.status is FleetRunStatus.QUEUED and time.monotonic() < deadline:
        time.sleep(0.01)
        detail = manager.get(started.fleet_run_id)

    manager.quiesce()
    manager.cancel_active_for_shutdown()
    manager.shutdown(wait=True)

    assert manager.get(started.fleet_run_id).run.status is FleetRunStatus.CANCELLED
    replacement = execution.reserve_direct(expected_durable_revision=database.durable_revision())
    execution.abandon(replacement)


def test_every_capability_explicitly_declares_effect_safety() -> None:
    from uv_fleet.core.capability_registry import capability_definitions

    assert capability_definitions()
    assert all(item.safety in set(CommandSafety) for item in capability_definitions())


class _FailingAdapter:
    def execute(self, request: CapabilityExecutionRequest) -> OperationExecution:
        raise RuntimeError("adapter failed after attempt admission")


def test_direct_executor_failure_preserves_unknown_attempt_and_blocks_replacement(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    journal = Journal(database)
    attempts = DirectOperationAttemptStore(database)
    execution = ExecutionCoordinator.for_database(database)
    executor = CapabilityExecutor(
        journal,
        execution,
        _FixedResolver(_FailingAdapter()),
        direct_attempts=attempts,
        runtime_safety=proven_runtime_safety(database),
    )
    repository = tmp_path / "repo"
    repository.mkdir()

    with pytest.raises(RuntimeError, match="adapter failed"):
        executor.run_direct(repository, OperationAction.UPDATE)

    unresolved = attempts.unresolved()
    assert len(unresolved) == 1
    assert unresolved[0].action is OperationAction.UPDATE
    with pytest.raises(DirectEffectQuarantined):
        executor.run_direct(repository, OperationAction.UPDATE)


def test_runtime_lifecycle_is_one_way() -> None:
    from uv_fleet.runtime.lifecycle import RuntimeLifecycle, RuntimeLifecycleState

    lifecycle = RuntimeLifecycle()
    assert lifecycle.state is RuntimeLifecycleState.BUILT
    assert lifecycle.mark_running() is RuntimeLifecycleState.RUNNING
    assert lifecycle.begin_quiesce() is True
    assert lifecycle.state is RuntimeLifecycleState.QUIESCING
    lifecycle.close()
    assert lifecycle.state is RuntimeLifecycleState.CLOSED
    assert lifecycle.begin_quiesce() is False
    assert lifecycle.mark_running() is RuntimeLifecycleState.CLOSED


def test_direct_attempt_transitions_are_idempotent_and_reject_rebinding(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    attempts = DirectOperationAttemptStore(database)
    repository = tmp_path / "repo"
    repository.mkdir()

    attempt = attempts.begin(
        repository,
        OperationAction.UPDATE,
        target=None,
        safety=CommandSafety.WORKTREE_MUTATION,
        baseline=baseline_for(repository),
    )
    attempts.start_effect(attempt.operation_id)
    unknown = attempts.mark_unknown(attempt.operation_id, note="crash")
    assert attempts.mark_unknown(attempt.operation_id, note="ignored") == unknown
    with pytest.raises(StateConflict):
        attempts.acknowledge(attempt.operation_id, note="must reconcile first")
    (repository / "pyproject.toml").write_text("[project]\nname='changed'\n", encoding="utf-8")
    reconciled = DirectOperationAttemptRecovery(attempts, Journal(database)).reconcile(attempt.operation_id)
    assert reconciled.status is EffectAttemptStatus.PARTIALLY_APPLIED
    acknowledged = attempts.acknowledge(attempt.operation_id, note="inspected")
    assert attempts.acknowledge(attempt.operation_id, note="again") == acknowledged
    with pytest.raises(StateConflict):
        attempts.complete(attempt.operation_id)
    with pytest.raises(OperationNotFound):
        attempts.get("op-missing")


def test_completed_direct_attempt_cannot_be_acknowledged(tmp_path: Path) -> None:
    database = LocalDatabase(tmp_path / "state.db")
    attempts = DirectOperationAttemptStore(database)
    repository = tmp_path / "repo"
    repository.mkdir()
    attempt = attempts.begin(
        repository,
        OperationAction.PLAN,
        target=None,
        safety=CommandSafety.READ_ONLY,
        baseline=baseline_for(repository),
    )
    attempts.start_effect(attempt.operation_id)
    attempts.complete(attempt.operation_id)
    with pytest.raises(StateConflict):
        attempts.acknowledge(attempt.operation_id)


def test_application_background_work_cannot_restart_after_quiesce() -> None:
    from uv_fleet.application import ApplicationRuntime
    from uv_fleet.runtime.lifecycle import RuntimeLifecycle

    class SchedulerStub:
        def __init__(self) -> None:
            self.starts = 0

        def start(self) -> None:
            self.starts += 1

    from types import SimpleNamespace
    from uv_fleet.core.models.runtime_safety import RuntimeSafetyProof
    from uv_fleet.core.vocabulary import RuntimeSafetyStatus

    runtime = object.__new__(ApplicationRuntime)
    runtime.lifecycle = RuntimeLifecycle()
    runtime.runtime_safety = SimpleNamespace(
        proof=lambda: RuntimeSafetyProof(status=RuntimeSafetyStatus.PROVEN_SAFE)
    )
    scheduler = SchedulerStub()
    runtime.workflow_scheduler = scheduler

    runtime.start_background()
    assert scheduler.starts == 1
    assert runtime.lifecycle.begin_quiesce() is True
    assert runtime.lifecycle.begin_quiesce() is False
    with pytest.raises(RuntimeQuiescing):
        runtime.start_background()
    assert scheduler.starts == 1


def test_cli_direct_quarantine_is_a_clean_domain_failure(tmp_path: Path, capsys) -> None:
    from types import SimpleNamespace
    from uv_fleet.cli_runtime import run_stateful_command

    class ExecutorStub:
        def run_direct(self, repository: Path, action: OperationAction):
            del repository, action
            raise DirectEffectQuarantined("inspect unresolved attempt before retry")

    runtime = SimpleNamespace(capability_executor=ExecutorStub())
    args = SimpleNamespace(
        command="run",
        repository=tmp_path / "repo",
        action=OperationAction.UPDATE.value,
        as_json=False,
    )
    assert run_stateful_command(runtime, args) == 2
    assert "inspect unresolved attempt before retry" in capsys.readouterr().out
