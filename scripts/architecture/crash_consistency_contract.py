from __future__ import annotations

from architecture.common import PYTHON_ROOT, ROOT, Violation


def check_crash_consistency_contract() -> list[Violation]:
    """Repository effects need a durable pre-effect identity and conservative restart policy."""
    violations: list[Violation] = []

    identity = PYTHON_ROOT / "core" / "identity.py"
    if "def repository_attempt_operation_id(" not in identity.read_text(encoding="utf-8"):
        violations.append(Violation(identity, "repository attempts need deterministic pre-effect operation IDs"))

    run_model = PYTHON_ROOT / "core" / "models" / "run.py"
    model_text = run_model.read_text(encoding="utf-8")
    for required in (
        'FleetRunEventType.REPOSITORY_CLAIMED: {"repository_id", "operation_id", "baseline"}',
        'code="REPOSITORY_EFFECT_OUTCOME_UNKNOWN"',
        'retryable=False',
        'code="RUN_PARTIALLY_COMMITTED_BY_RESTART"',
    ):
        if required not in model_text:
            violations.append(Violation(run_model, f"missing crash-consistency failure/attempt contract: {required}"))

    projection = PYTHON_ROOT / "core" / "run_projection.py"
    projection_text = projection.read_text(encoding="utf-8")
    for required in (
        "claimed_operations",
        "does not match its durable claim",
        "effect_started_repositories",
        "def open_repository_attempts(",
    ):
        if required not in projection_text:
            violations.append(Violation(projection, f"run projection must validate durable attempt lineage: {required}"))

    journal = PYTHON_ROOT / "runtime" / "journal.py"
    journal_text = journal.read_text(encoding="utf-8")
    for required in (
        "repository_attempt_operation_id(",
        "existing == canonical",
        "another report",
    ):
        if required not in journal_text:
            violations.append(Violation(journal, f"Journal must own attempt identity/idempotent commit semantics: {required}"))

    target_execution = PYTHON_ROOT / "services" / "fleet_target_execution.py"
    target_text = target_execution.read_text(encoding="utf-8")
    claim = target_text.find("operation_id = self._journal.claim_repository(")
    effect_start = target_text.find("self._journal.start_repository_effect(")
    execute = target_text.find("operation_id=operation_id")
    if claim < 0 or effect_start < 0 or execute < 0 or not (claim < effect_start < execute):
        violations.append(Violation(target_execution, "claimed attempt ID must cross the effect-start boundary before capability execution"))

    adapter_contract = PYTHON_ROOT / "core" / "ports" / "capability_adapter.py"
    if "operation_id: str | None" not in adapter_contract.read_text(encoding="utf-8"):
        violations.append(Violation(adapter_contract, "capability execution requests must carry the preclaimed operation ID"))

    recovery = PYTHON_ROOT / "services" / "run_recovery.py"
    if not recovery.exists():
        violations.append(Violation(recovery, "FleetRunRecovery is required for explicit restart reconciliation"))
    else:
        recovery_text = recovery.read_text(encoding="utf-8")
        for required in (
            "open_repository_attempts(",
            "uncertain_repository_effects(",
            "partial_recovery(",
            "active.progress.completed == active.progress.total",
        ):
            if required not in recovery_text:
                violations.append(Violation(recovery, f"restart reconciliation is missing: {required}"))

    state = PYTHON_ROOT / "runtime" / "state.py"
    if "recover_interrupted_run" in state.read_text(encoding="utf-8"):
        violations.append(Violation(state, "restart execution policy must not return to LocalState persistence ownership"))

    application = PYTHON_ROOT / "application.py"
    if "FleetRunRecovery(state.journal, execution).recover()" not in application.read_text(encoding="utf-8"):
        violations.append(Violation(application, "ApplicationRuntime must reconcile interrupted runs after execution composition"))

    tests = ROOT / "tests" / "unit" / "test_phase98_104_crash_consistency.py"
    if not tests.exists():
        violations.append(Violation(tests, "crash consistency regression suite is required"))

    agents = ROOT / "AGENTS.md"
    if "At-most-once automatic replay" not in agents.read_text(encoding="utf-8"):
        violations.append(Violation(agents, "AGENTS.md must explain the external-effect crash boundary"))

    return violations
