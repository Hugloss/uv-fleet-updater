from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from uv_fleet.core.capability_model import ResolvedCapabilityIntent
from uv_fleet.core.capability_registry import resolve_capability_intent
from uv_fleet.core.identity import repository_attempt_operation_id, repository_id
from uv_fleet.core.errors import RuntimeSafetyStale
from uv_fleet.core.models.operation import OperationExecution
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.ports.capability_adapter import (
    CapabilityAdapterResolver,
    CapabilityExecutionRequest,
)
from uv_fleet.core.vocabulary import EffectAttemptStatus, OperationAction
from uv_fleet.engine.git import fingerprint
from uv_fleet.runtime.execution import ExecutionCommitBoundary, ExecutionCoordinator, ExecutionSession
from uv_fleet.runtime.direct_attempts import DirectOperationAttemptStore
from uv_fleet.runtime.journal import Journal
from uv_fleet.runtime.fault_injection import FaultInjector, FaultPoint, NoFaultInjector
from uv_fleet.services.runtime_safety import RuntimeSafetyService
from uv_fleet.services.capability_adapters import DefaultCapabilityAdapterRegistry
from uv_fleet.services.repository_effect_fence import RepositoryEffectFence


class CapabilityExecutor:
    """Perform one resolved capability and atomically commit its canonical result."""

    def __init__(
        self,
        journal: Journal,
        execution: ExecutionCoordinator,
        adapters: CapabilityAdapterResolver | None = None,
        *,
        direct_attempts: DirectOperationAttemptStore,
        runtime_safety: RuntimeSafetyService,
        faults: FaultInjector | None = None,
        effect_fence: RepositoryEffectFence | None = None,
    ) -> None:
        self._commit = ExecutionCommitBoundary(journal)
        self._execution = execution
        self._adapters = adapters or DefaultCapabilityAdapterRegistry()
        self._direct_attempts = direct_attempts
        self._runtime_safety = runtime_safety
        self._faults = faults or NoFaultInjector()
        self._effect_fence = effect_fence or RepositoryEffectFence()

    def run_direct(
        self,
        repository: Path,
        action: OperationAction,
        *,
        target: OperationTarget | None = None,
    ) -> OperationExecution:
        intent = resolve_capability_intent(action, target)
        capability = intent.definition
        ticket = None
        for _ in range(3):
            proof = self._runtime_safety.admit_effects()
            assert proof.durable_revision is not None
            try:
                ticket = self._execution.reserve_direct(
                    expected_durable_revision=proof.durable_revision
                )
                break
            except RuntimeSafetyStale:
                continue
        if ticket is None:
            raise RuntimeSafetyStale(
                "Durable state kept changing while direct execution admission was being established"
            )
        with self._execution.activate(ticket) as session:
            baseline = fingerprint(repository)
            attempt = self._direct_attempts.begin(
                repository,
                action,
                target=target,
                safety=capability.safety,
                baseline=baseline,
            )
            self._faults.hit(FaultPoint.AFTER_DIRECT_ATTEMPT_CLAIM)
            try:
                self._effect_fence.verify(repository, baseline, session.cancel_requested)
                self._direct_attempts.start_effect(attempt.operation_id)
                self._faults.hit(FaultPoint.AFTER_DIRECT_EFFECT_STARTED)
                result = self._run_and_commit(
                    CapabilityExecutionRequest(
                        repository=repository,
                        action=intent.action,
                        fleet_run_id=None,
                        operation_id=attempt.operation_id,
                        target=target,
                        cancel_requested=session.cancel_requested,
                    ),
                    session,
                    intent,
                )
            except BaseException as exc:
                current = self._direct_attempts.get(attempt.operation_id)
                if current.status is EffectAttemptStatus.CLAIMED:
                    self._direct_attempts.confirm_not_applied(
                        attempt.operation_id,
                        note=f"Execution stopped before effects started: {exc.__class__.__name__}",
                    )
                elif current.status is EffectAttemptStatus.EFFECT_STARTED:
                    self._direct_attempts.mark_unknown(
                        attempt.operation_id,
                        note=f"Execution ended after effects started but before a canonical report was committed: {exc.__class__.__name__}",
                    )
                raise
            self._direct_attempts.complete(attempt.operation_id)
            return result

    def run_fleet(
        self,
        repository: Path,
        intent: ResolvedCapabilityIntent,
        *,
        fleet_run_id: str,
        operation_id: str | None = None,
        session: ExecutionSession,
        cancel_requested: Callable[[], bool],
    ) -> OperationExecution:
        session.assert_fleet_owner(fleet_run_id)
        operation_id = operation_id or repository_attempt_operation_id(
            fleet_run_id,
            repository_id(repository),
        )
        return self._run_and_commit(
            CapabilityExecutionRequest(
                repository=repository,
                action=intent.action,
                fleet_run_id=fleet_run_id,
                operation_id=operation_id,
                target=intent.target,
                cancel_requested=cancel_requested,
            ),
            session,
            intent,
        )

    def _run_and_commit(
        self,
        request: CapabilityExecutionRequest,
        session: ExecutionSession,
        intent: ResolvedCapabilityIntent,
    ) -> OperationExecution:
        adapter = self._adapters.resolve(intent.definition)
        self._faults.hit(FaultPoint.BEFORE_ADAPTER)
        result = adapter.execute(request)
        self._faults.hit(FaultPoint.AFTER_ADAPTER)
        self._faults.hit(FaultPoint.BEFORE_OPERATION_COMMIT)
        self._commit.commit(session, result.report)
        self._faults.hit(FaultPoint.AFTER_OPERATION_COMMIT)
        return result
