from __future__ import annotations

from architecture.common import PYTHON_ROOT, ROOT, Violation


def check_runtime_safety_epoch_contract() -> list[Violation]:
    """Safety proofs must come from one durable cut and still be CAS-bound at admission."""
    violations: list[Violation] = []
    revision = PYTHON_ROOT / "runtime" / "durable_revision.py"
    cut = PYTHON_ROOT / "runtime" / "safety_cut.py"
    proof_model = PYTHON_ROOT / "core" / "models" / "runtime_safety.py"
    auditor = PYTHON_ROOT / "services" / "invariant_auditor.py"
    safety_service = PYTHON_ROOT / "services" / "runtime_safety.py"
    lease = PYTHON_ROOT / "runtime" / "execution" / "sqlite_lease.py"
    executor = PYTHON_ROOT / "services" / "capability_executor.py"
    manager = PYTHON_ROOT / "services" / "run_manager.py"
    fleet_admission = PYTHON_ROOT / "services" / "fleet_admission.py"
    state = PYTHON_ROOT / "runtime" / "state.py"
    journal = PYTHON_ROOT / "runtime" / "journal.py"
    workflows = PYTHON_ROOT / "runtime" / "workflow_executions.py"

    revision_text = revision.read_text(encoding="utf-8")
    for token in ("def read_durable_revision(", "def require_durable_revision(", "RuntimeSafetyStale"):
        if token not in revision_text:
            violations.append(Violation(revision, f"durable revision owner missing {token!r}"))
    if "state_revision" in revision_text:
        violations.append(Violation(revision, "global safety epoch must use durable_revision vocabulary only"))

    cut_text = cut.read_text(encoding="utf-8")
    for token in ("class RuntimeSafetyCut", "durable_revision: int", "journal:", "active_lease:", "direct_attempts:", "active_workflows:"):
        if token not in cut_text:
            violations.append(Violation(cut, f"canonical safety cut missing {token!r}"))

    proof_text = proof_model.read_text(encoding="utf-8")
    for token in ("durable_revision: int | None", "journal_revision: int | None", "class RuntimeSafetyAssessment"):
        if token not in proof_text:
            violations.append(Violation(proof_model, f"runtime proof/assessment must carry {token!r}"))

    auditor_text = auditor.read_text(encoding="utf-8")
    for token in (
        "def read_cut(",
        "with self._database.transaction() as connection:",
        "read_durable_revision(connection)",
        "self._journal.read_view_from_connection(connection)",
        "self._execution.active_lease_in(connection)",
        "self._attempts.all_in(connection)",
        "self._workflows.active_in(connection)",
        "def repair_plan(self, audit: InvariantAudit)",
    ):
        if token not in auditor_text:
            violations.append(Violation(auditor, f"single-cut audit missing {token!r}"))
    for forbidden in ("max_snapshot_attempts", "SAFETY_PROOF_UNSTABLE", "before_revision =", "after_revision ="):
        if forbidden in auditor_text:
            violations.append(Violation(auditor, f"multi-read stable-cut reconstruction must stay removed: {forbidden!r}"))

    service_text = safety_service.read_text(encoding="utf-8")
    for token in ("def assess(", "cut = self._auditor.read_cut()", "self._auditor.audit(cut)", "proof.durable_revision != current_revision", "def admit_effects("):
        if token not in service_text:
            violations.append(Violation(safety_service, f"revision-aware assessment/admission missing {token!r}"))

    lease_text = lease.read_text(encoding="utf-8")
    for token in (
        "expected_durable_revision: int",
        "require_durable_revision(connection, expected_durable_revision)",
        "def acquire_fleet_with(",
        "with self._database.transaction(write=True) as connection:",
    ):
        if token not in lease_text:
            violations.append(Violation(lease, f"lease CAS admission missing {token!r}"))
    if "heartbeat(self, lease" not in lease_text or "revisioned=False" not in lease_text:
        violations.append(Violation(lease, "heartbeats must stay outside the durable safety revision"))

    executor_text = executor.read_text(encoding="utf-8")
    if "expected_durable_revision=proof.durable_revision" not in executor_text:
        violations.append(Violation(executor, "direct lease admission must CAS the proved durable revision"))

    admission_text = fleet_admission.read_text(encoding="utf-8")
    for token in (
        "with self._state.database.transaction() as connection:",
        "cut = self._auditor.read_cut_in(connection)",
        "self._state.read_view_in(connection, journal=cut.journal)",
        "proof = self._runtime_safety.admit_cut(cut)",
        "self._fleet.target_selection(",
        "durable_revision=proof.durable_revision",
    ):
        if token not in admission_text:
            violations.append(Violation(fleet_admission, f"single-observation Fleet admission missing {token!r}"))
    for forbidden in ("for _ in range(3)", "proof.durable_revision != selection.durable_revision"):
        if forbidden in admission_text or forbidden in manager.read_text(encoding="utf-8"):
            violations.append(Violation(fleet_admission, f"split-observation Fleet admission retry must stay removed: {forbidden!r}"))
    if "def read_view_in(" not in state.read_text(encoding="utf-8"):
        violations.append(Violation(state, "LocalState must support caller-owned durable admission transactions"))

    manager_text = manager.read_text(encoding="utf-8")
    for token in (
        "plan = self._admission.plan(",
        "expected_durable_revision=plan.durable_revision",
        "self._execution.reserve_fleet_with(",
        "self._journal.admit_run_in(",
    ):
        if token not in manager_text:
            violations.append(Violation(manager, f"atomic FleetRun admission missing {token!r}"))

    if "def admit_run_in(" not in journal.read_text(encoding="utf-8"):
        violations.append(Violation(journal, "Journal must support caller-owned atomic FleetRun admission"))

    workflow_text = workflows.read_text(encoding="utf-8")
    for token in ("expected_durable_revision: int", "require_durable_revision(connection, expected_durable_revision)", "record_version"):
        if token not in workflow_text:
            violations.append(Violation(workflows, f"workflow admission/CAS missing {token!r}"))

    for path in (ROOT / "README.md", ROOT / "AGENTS.md", ROOT / "docs" / "SAFETY.md"):
        text = path.read_text(encoding="utf-8").lower()
        for phrase in ("revision-bound safety proof", "stale proof", "lease + run_admitted", "runtime safety cut"):
            if phrase not in text:
                violations.append(Violation(path, f"revision-bound safety rationale must document {phrase!r}"))

    return violations
