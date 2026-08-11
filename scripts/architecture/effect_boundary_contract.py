from __future__ import annotations

from architecture.common import PYTHON_ROOT, ROOT, Violation


def check_effect_boundary_contract() -> list[Violation]:
    """Repository work must distinguish durable intent from the point external effects may begin."""
    violations: list[Violation] = []

    run_vocab = PYTHON_ROOT / "core" / "vocabulary" / "run.py"
    run_text = run_vocab.read_text(encoding="utf-8")
    for required in ("REPOSITORY_CLAIMED", "REPOSITORY_EFFECT_STARTED"):
        if required not in run_text:
            violations.append(Violation(run_vocab, f"missing explicit repository effect stage: {required}"))
    if "REPOSITORY_STARTED" in run_text:
        violations.append(Violation(run_vocab, "ambiguous REPOSITORY_STARTED vocabulary is forbidden"))

    operation_vocab = PYTHON_ROOT / "core" / "vocabulary" / "operation.py"
    operation_text = operation_vocab.read_text(encoding="utf-8")
    for required in ("CLAIMED = \"CLAIMED\"", "EFFECT_STARTED = \"EFFECT_STARTED\""):
        if required not in operation_text:
            violations.append(Violation(operation_vocab, f"direct attempts need explicit stage: {required}"))
    if 'STARTED = "STARTED"' in operation_text:
        violations.append(Violation(operation_vocab, "ambiguous direct STARTED status is forbidden"))

    fence = PYTHON_ROOT / "services" / "repository_effect_fence.py"
    fence_text = fence.read_text(encoding="utf-8") if fence.exists() else ""
    for required in ("class RepositoryEffectFence", "cancel_requested()", "current.state_id != baseline.state_id", "RepositoryStateChanged"):
        if required not in fence_text:
            violations.append(Violation(fence, f"repository effect fence is incomplete: {required}"))

    target = PYTHON_ROOT / "services" / "fleet_target_execution.py"
    target_text = target.read_text(encoding="utf-8")
    ordered = [
        target_text.find("self._journal.claim_repository("),
        target_text.find("self._effect_fence.verify("),
        target_text.find("self._journal.start_repository_effect("),
        target_text.find("self._executor.run_fleet("),
    ]
    if any(index < 0 for index in ordered) or ordered != sorted(ordered):
        violations.append(Violation(target, "Fleet repository execution must be claim -> fence -> effect-start -> adapter"))

    executor = PYTHON_ROOT / "services" / "capability_executor.py"
    executor_text = executor.read_text(encoding="utf-8")
    for required in (
        "self._effect_fence.verify(repository, baseline, session.cancel_requested)",
        "self._direct_attempts.start_effect(attempt.operation_id)",
        "DirectAttemptStatus.CLAIMED",
        "confirm_not_applied(",
        "DirectAttemptStatus.EFFECT_STARTED",
        "mark_unknown(",
    ):
        if required not in executor_text:
            violations.append(Violation(executor, f"direct effect boundary is incomplete: {required}"))

    recovery = PYTHON_ROOT / "services" / "direct_attempt_recovery.py"
    recovery_text = recovery.read_text(encoding="utf-8")
    for required in ("DirectAttemptStatus.CLAIMED", "confirm_not_applied(", "DirectAttemptStatus.EFFECT_STARTED", "mark_unknown("):
        if required not in recovery_text:
            violations.append(Violation(recovery, f"restart recovery must distinguish claim from effect start: {required}"))

    tests = ROOT / "tests" / "unit" / "test_phase126_132_effect_boundary.py"
    if not tests.exists():
        violations.append(Violation(tests, "two-stage effect-boundary regression suite is required"))

    agents = ROOT / "AGENTS.md"
    if "claim -> fence -> effect-start" not in agents.read_text(encoding="utf-8"):
        violations.append(Violation(agents, "AGENTS.md must preserve the two-stage external-effect boundary"))

    return violations
