from __future__ import annotations

from threading import Lock

from uv_fleet.core.errors import RuntimeSafetyBlocked
from uv_fleet.core.models.recovery import InvariantAudit
from uv_fleet.core.models.runtime_safety import RuntimeSafetyProof
from uv_fleet.core.vocabulary import RuntimeSafetyStatus


class RuntimeSafetyGate:
    """Process-local admission gate; facts are proved elsewhere and recorded atomically here."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._proof = RuntimeSafetyProof(status=RuntimeSafetyStatus.UNPROVEN)

    def record(self, audit: InvariantAudit) -> RuntimeSafetyProof:
        proof = RuntimeSafetyProof(
            status=RuntimeSafetyStatus.PROVEN_SAFE if audit.healthy else RuntimeSafetyStatus.DEGRADED,
            durable_revision=audit.durable_revision,
            journal_revision=audit.journal_revision,
            findings=list(audit.findings),
        )
        with self._lock:
            self._proof = proof
        return proof

    def proof(self) -> RuntimeSafetyProof:
        with self._lock:
            return self._proof.model_copy(deep=True)

    def require_effects_allowed(self) -> RuntimeSafetyProof:
        proof = self.proof()
        if proof.effects_allowed:
            return proof
        codes = ", ".join(item.code for item in proof.findings) or "startup proof has not completed"
        raise RuntimeSafetyBlocked(
            f"External-effect admission is blocked while runtime safety is {proof.status.value}: {codes}"
        )
