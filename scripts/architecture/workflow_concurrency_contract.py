from __future__ import annotations

from architecture.common import PYTHON_ROOT, Violation


def check_workflow_single_observation_contract() -> list[Violation]:
    """A workflow advancement must decide from one immutable FleetRun observation."""
    engine = PYTHON_ROOT / "services" / "workflow_execution.py"
    text = engine.read_text(encoding="utf-8")
    violations: list[Violation] = []
    lookup = "detail = self._claimed_run_detail(current)"
    if text.count(lookup) != 1:
        violations.append(
            Violation(
                engine,
                "workflow advancement must read the active FleetRun exactly once per decision; "
                "multiple reads recreate a terminal-state TOCTOU race",
            )
        )
    if "_advance_completed_run(plan, current, detail)" not in text:
        violations.append(
            Violation(
                engine,
                "pass the single observed FleetRunDetail into completion logic instead of re-reading it",
            )
        )
    return violations
