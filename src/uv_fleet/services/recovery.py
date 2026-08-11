from __future__ import annotations

from uv_fleet.core.models.direct_attempt import DirectOperationAttempt
from uv_fleet.core.models.recovery_status import RecoveryStatus
from uv_fleet.runtime.direct_attempts import DirectOperationAttemptStore
from uv_fleet.services.direct_attempt_recovery import DirectOperationAttemptRecovery
from uv_fleet.services.invariant_auditor import SystemInvariantAuditor
from uv_fleet.services.runtime_safety import RuntimeSafetyService


class RecoveryService:
    """Operator-facing recovery facade; evidence classification is separate from effect execution."""

    def __init__(
        self,
        attempts: DirectOperationAttemptStore,
        direct_recovery: DirectOperationAttemptRecovery,
        auditor: SystemInvariantAuditor,
        runtime_safety: RuntimeSafetyService,
    ) -> None:
        self._attempts = attempts
        self._direct_recovery = direct_recovery
        self._auditor = auditor
        self._runtime_safety = runtime_safety

    def status(self) -> RecoveryStatus:
        assessment = self._runtime_safety.assess()
        return RecoveryStatus(
            unresolved_direct_attempts=assessment.unresolved_direct_attempts,
            invariants=assessment.audit,
            repair_plan=assessment.repair_plan,
            runtime_safety=assessment.proof,
        )

    def reconcile(self, operation_id: str) -> DirectOperationAttempt:
        attempt = self._direct_recovery.reconcile(operation_id)
        self._runtime_safety.refresh()
        return attempt

    def acknowledge(self, operation_id: str, *, note: str) -> DirectOperationAttempt:
        attempt = self._attempts.acknowledge(operation_id, note=note)
        self._runtime_safety.refresh()
        return attempt
