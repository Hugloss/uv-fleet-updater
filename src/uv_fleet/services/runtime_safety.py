from __future__ import annotations

from uv_fleet.core.errors import RuntimeSafetyBlocked
from uv_fleet.core.models.runtime_safety import RuntimeSafetyProof
from uv_fleet.runtime.safety import RuntimeSafetyGate
from uv_fleet.services.invariant_auditor import SystemInvariantAuditor


class RuntimeSafetyService:
    """Refresh and expose the current invariant proof used by mutation admission."""

    def __init__(self, auditor: SystemInvariantAuditor, gate: RuntimeSafetyGate) -> None:
        self._auditor = auditor
        self._gate = gate

    def refresh(self) -> RuntimeSafetyProof:
        return self._gate.record(self._auditor.audit())

    def proof(self) -> RuntimeSafetyProof:
        return self._gate.proof()

    def admit_effects(self) -> RuntimeSafetyProof:
        proof = self._gate.proof()
        current_revision = self._auditor.current_state_revision()
        if proof.state_revision != current_revision:
            proof = self.refresh()
        return self._gate.require_effects_allowed()

    def effects_allowed(self) -> bool:
        try:
            self.admit_effects()
        except RuntimeSafetyBlocked:
            return False
        return True
