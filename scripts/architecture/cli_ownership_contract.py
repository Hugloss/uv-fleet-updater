from __future__ import annotations

from architecture.common import PYTHON_ROOT, Violation


RUNTIME_OWNERS = (
    "cli_runtime_operations.py",
    "cli_runtime_state.py",
    "cli_runtime_recovery.py",
    "cli_runtime_observability.py",
)


def check_cli_ownership_contract() -> list[Violation]:
    violations: list[Violation] = []
    cli = PYTHON_ROOT / "cli.py"
    dispatch = PYTHON_ROOT / "cli_runtime.py"
    parser = PYTHON_ROOT / "cli_parser.py"
    developer = PYTHON_ROOT / "cli_developer.py"
    for path in (cli, dispatch, parser, developer, *(PYTHON_ROOT / name for name in RUNTIME_OWNERS)):
        if not path.exists():
            violations.append(Violation(path, "focused CLI owner is missing"))
    if len(cli.read_text(encoding="utf-8").splitlines()) > 60:
        violations.append(Violation(cli, "cli.py must remain a thin process entrypoint"))
    if len(dispatch.read_text(encoding="utf-8").splitlines()) > 60:
        violations.append(Violation(dispatch, "cli_runtime.py must remain a thin stateful command dispatcher"))
    dispatch_text = dispatch.read_text(encoding="utf-8")
    for owner in ("run_operation_command", "run_state_command", "run_recovery_command", "run_observability_command"):
        if owner not in dispatch_text:
            violations.append(Violation(dispatch, f"stateful CLI dispatch must delegate to {owner}"))
    return violations
