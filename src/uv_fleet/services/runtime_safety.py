from __future__ import annotations

from uv_fleet.core.errors import RuntimeSafetyBlocked
from uv_fleet.core.models.runtime_safety import RuntimeSafetyAssessment, RuntimeSafetyProof
from uv_fleet.runtime.safety_cut import RuntimeSafetyCut
from uv_fleet.runtime.safety import RuntimeSafetyGate
from uv_fleet.services.invariant_auditor import SystemInvariantAuditor


class RuntimeSafetyService:
    """Create one revision-bound assessment and expose its admission proof."""

    def __init__(self, auditor: SystemInvariantAuditor, gate: RuntimeSafetyGate) -> None:
        self._auditor = auditor
        self._gate = gate

    def assess(self) -> RuntimeSafetyAssessment:
        cut = self._auditor.read_cut()
        audit = self._auditor.audit(cut)
        proof = self._gate.record(audit)
        return RuntimeSafetyAssessment(
            proof=proof,
            audit=audit,
            repair_plan=self._auditor.repair_plan(audit),
            unresolved_direct_attempts=self._auditor.unresolved_attempts(cut),
        )

    def refresh(self) -> RuntimeSafetyProof:
        # The auditor itself owns the single transactional cut.  Keeping refresh on
        # the narrow audit protocol also makes safety-gate tests/fakes model the real boundary.
        return self._gate.record(self._auditor.audit())

    def admit_cut(self, cut: RuntimeSafetyCut) -> RuntimeSafetyProof:
        """Record and require safety from one already captured durable observation."""
        self._gate.record(self._auditor.audit(cut))
        return self._gate.require_effects_allowed()

    def proof(self) -> RuntimeSafetyProof:
        return self._gate.proof()

    def admit_effects(self) -> RuntimeSafetyProof:
        proof = self._gate.proof()
        current_revision = self._auditor.current_durable_revision()
        if proof.durable_revision != current_revision:
            proof = self.refresh()
        return self._gate.require_effects_allowed()

    def effects_allowed(self) -> bool:
        try:
            self.admit_effects()
        except RuntimeSafetyBlocked:
            return False
        return True
