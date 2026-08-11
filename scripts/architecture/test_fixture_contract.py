from __future__ import annotations

from architecture.common import ROOT, Violation


def check_test_fixture_ownership() -> list[Violation]:
    violations: list[Violation] = []
    tests = ROOT / "tests"
    for forbidden in (tests / "helpers.py", tests / "support.py"):
        if forbidden.exists():
            violations.append(Violation(forbidden, "test helpers must have focused factory/fake ownership"))
    required = (
        tests / "factories" / "operation_reports.py",
        tests / "factories" / "repository_state.py",
        tests / "factories" / "runtime_stack.py",
        tests / "fakes" / "capability_adapters.py",
    )
    for path in required:
        if not path.exists():
            violations.append(Violation(path, "focused test factory/fake owner is missing"))
    return violations
