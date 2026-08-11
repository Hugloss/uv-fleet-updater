from __future__ import annotations

from architecture.common import PYTHON_ROOT, ROOT, Violation


def check_runtime_safety_epoch_contract() -> list[Violation]:
    violations: list[Violation] = []
    revision = PYTHON_ROOT / "runtime" / "state_revision.py"
    proof_model = PYTHON_ROOT / "core" / "models" / "runtime_safety.py"
    auditor = PYTHON_ROOT / "services" / "invariant_auditor.py"
    safety_service = PYTHON_ROOT / "services" / "runtime_safety.py"
    lease = PYTHON_ROOT / "runtime" / "execution" / "sqlite_lease.py"
    executor = PYTHON_ROOT / "services" / "capability_executor.py"
    manager = PYTHON_ROOT / "services" / "run_manager.py"
    journal = PYTHON_ROOT / "runtime" / "journal.py"
    workflows = PYTHON_ROOT / "runtime" / "workflow_executions.py"

    for token in ("def read_state_revision(", "def require_state_revision(", "RuntimeSafetyStale"):
        if token not in revision.read_text(encoding="utf-8"):
            violations.append(Violation(revision, f"durable revision owner missing {token!r}"))

    proof_text = proof_model.read_text(encoding="utf-8")
    for token in ("state_revision: int | None", "journal_revision: int | None"):
        if token not in proof_text:
            violations.append(Violation(proof_model, f"runtime proof must carry {token!r}"))

    auditor_text = auditor.read_text(encoding="utf-8")
    for token in (
        "before_revision = self.current_state_revision()",
        "after_revision = self.current_state_revision()",
        "SAFETY_PROOF_UNSTABLE",
        "journal_revision=view.revision",
    ):
        if token not in auditor_text:
            violations.append(Violation(auditor, f"stable-cut audit missing {token!r}"))

    service_text = safety_service.read_text(encoding="utf-8")
    for token in ("proof.state_revision != current_revision", "proof = self.refresh()", "def admit_effects("):
        if token not in service_text:
            violations.append(Violation(safety_service, f"revision-aware admission missing {token!r}"))

    lease_text = lease.read_text(encoding="utf-8")
    for token in (
        "expected_state_revision: int",
        "require_state_revision(connection, expected_state_revision)",
        "def acquire_fleet_with(",
        "with self._database.transaction(write=True) as connection:",
    ):
        if token not in lease_text:
            violations.append(Violation(lease, f"lease CAS admission missing {token!r}"))
    if "heartbeat(self, lease" not in lease_text or "revisioned=False" not in lease_text:
        violations.append(Violation(lease, "heartbeats must stay outside the durable safety revision"))

    executor_text = executor.read_text(encoding="utf-8")
    if "expected_state_revision=proof.state_revision" not in executor_text:
        violations.append(Violation(executor, "direct lease admission must CAS the proved durable revision"))

    manager_text = manager.read_text(encoding="utf-8")
    for token in (
        "selection = self._fleet.target_selection(",
        "proof.state_revision != selection.state_revision",
        "self._execution.reserve_fleet_with(",
        "self._journal.admit_run_in(",
    ):
        if token not in manager_text:
            violations.append(Violation(manager, f"atomic FleetRun admission missing {token!r}"))

    if "def admit_run_in(" not in journal.read_text(encoding="utf-8"):
        violations.append(Violation(journal, "Journal must support caller-owned atomic FleetRun admission"))

    workflow_text = workflows.read_text(encoding="utf-8")
    for token in ("expected_state_revision: int", "require_state_revision(connection, expected_state_revision)"):
        if token not in workflow_text:
            violations.append(Violation(workflows, f"workflow admission CAS missing {token!r}"))

    for path in (ROOT / "README.md", ROOT / "AGENTS.md", ROOT / "docs" / "SAFETY.md"):
        text = path.read_text(encoding="utf-8").lower()
        for phrase in ("revision-bound safety proof", "stale proof", "lease + run_admitted"):
            if phrase not in text:
                violations.append(Violation(path, f"revision-bound safety rationale must document {phrase!r}"))

    return violations
