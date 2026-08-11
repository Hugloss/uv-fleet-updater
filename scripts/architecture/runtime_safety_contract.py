from __future__ import annotations

from architecture.common import PYTHON_ROOT, ROOT, Violation


def check_runtime_safety_contract() -> list[Violation]:
    violations: list[Violation] = []
    safety = PYTHON_ROOT / "runtime" / "safety.py"
    safety_service = PYTHON_ROOT / "services" / "runtime_safety.py"
    application = PYTHON_ROOT / "application.py"
    executor = PYTHON_ROOT / "services" / "capability_executor.py"
    manager = PYTHON_ROOT / "services" / "run_manager.py"
    workflows = PYTHON_ROOT / "services" / "workflows.py"
    scheduler = PYTHON_ROOT / "runtime" / "workflow_scheduler.py"
    health = PYTHON_ROOT / "services" / "system_health.py"
    recovery = PYTHON_ROOT / "services" / "recovery.py"

    safety_text = safety.read_text(encoding="utf-8")
    for token in (
        "class RuntimeSafetyGate",
        "RuntimeSafetyStatus.UNPROVEN",
        "def record(",
        "def require_effects_allowed(",
        "RuntimeSafetyBlocked",
    ):
        if token not in safety_text:
            violations.append(Violation(safety, f"runtime safety gate missing {token!r}"))

    service_text = safety_service.read_text(encoding="utf-8")
    for token in (
        "class RuntimeSafetyService",
        "self._auditor.audit()",
        "self._gate.record(",
        "def admit_effects(",
        "self._auditor.current_state_revision()",
    ):
        if token not in service_text:
            violations.append(Violation(safety_service, f"runtime safety proof owner missing {token!r}"))

    app_text = application.read_text(encoding="utf-8")
    recovery_index = app_text.find("FleetRunRecovery(state.journal, execution).recover()")
    proof_index = app_text.find("service.refresh()", recovery_index)
    if min(recovery_index, proof_index) < 0 or recovery_index >= proof_index:
        violations.append(Violation(application, "startup recovery must complete before the runtime safety proof is recorded"))
    if "if self.runtime_safety.proof().effects_allowed:" not in app_text:
        violations.append(Violation(application, "degraded startup must not start background workflow scheduling"))

    executor_text = executor.read_text(encoding="utf-8")
    proof_index = executor_text.find("self._runtime_safety.admit_effects()")
    reserve_index = executor_text.find("self._execution.reserve_direct(", proof_index)
    if min(proof_index, reserve_index) < 0 or proof_index >= reserve_index:
        violations.append(Violation(executor, "direct effects must prove runtime safety before execution admission"))

    manager_text = manager.read_text(encoding="utf-8")
    proof_index = manager_text.find("self._runtime_safety.admit_effects()")
    reserve_index = manager_text.find("self._execution.reserve_fleet_with(", proof_index)
    if min(proof_index, reserve_index) < 0 or proof_index >= reserve_index:
        violations.append(Violation(manager, "FleetRun admission must prove runtime safety before atomic lease/run admission"))

    workflow_text = workflows.read_text(encoding="utf-8")
    for token in ("self._runtime_safety.admit_effects()", "if not self._runtime_safety.effects_allowed():"):
        if token not in workflow_text:
            violations.append(Violation(workflows, f"workflow admission/scheduling safety contract missing {token!r}"))

    scheduler_text = scheduler.read_text(encoding="utf-8")
    for token in ("last_failure: BackgroundFailure | None", "BackgroundFailure.from_exception(", "BackgroundFailureStage.WORKFLOW_SCHEDULER"):
        if token not in scheduler_text:
            violations.append(Violation(scheduler, f"typed background failure contract missing {token!r}"))
    if "last_error" in scheduler_text:
        violations.append(Violation(scheduler, "background worker failures must not collapse back to last_error strings"))

    if "self._runtime_safety.refresh()" not in health.read_text(encoding="utf-8"):
        violations.append(Violation(health, "health inspection must refresh the runtime invariant proof"))
    recovery_text = recovery.read_text(encoding="utf-8")
    if recovery_text.count("self._runtime_safety.refresh()") < 3:
        violations.append(Violation(recovery, "recovery status/transitions must refresh the shared runtime safety proof"))

    for path in (ROOT / "README.md", ROOT / "AGENTS.md", ROOT / "docs" / "SAFETY.md"):
        text = path.read_text(encoding="utf-8")
        for phrase in ("prove before mutate", "fail-open", "automatic corruption repair"):
            if phrase.lower() not in text.lower():
                violations.append(Violation(path, f"runtime safety rationale must document {phrase!r}"))

    return violations
