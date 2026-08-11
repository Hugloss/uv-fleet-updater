from __future__ import annotations

import ast
from pathlib import Path

from architecture.common import PYTHON_ROOT, Violation


def _generic_boundary_failures(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    failures: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call) and isinstance(node.exc.func, ast.Name):
            if node.exc.func.id in {"ValueError", "KeyError", "RuntimeError"}:
                failures.append(f"raises generic {node.exc.func.id}")
        if isinstance(node, ast.ExceptHandler) and isinstance(node.type, ast.Name):
            if node.type.id in {"ValueError", "KeyError", "RuntimeError"}:
                failures.append(f"catches generic {node.type.id}")
    return failures


def check_error_semantics_contract() -> list[Violation]:
    violations: list[Violation] = []
    errors = PYTHON_ROOT / "core" / "errors.py"
    errors_text = errors.read_text(encoding="utf-8")
    for token in (
        "class ErrorKind(StrEnum)",
        "INVALID_REQUEST =",
        "NOT_FOUND =",
        "CONFLICT =",
        "INTERNAL =",
        "class FleetDomainError",
        "kind = ErrorKind.INTERNAL",
    ):
        if token not in errors_text:
            violations.append(Violation(errors, f"typed domain failure contract missing {token!r}"))

    api_errors = PYTHON_ROOT / "api" / "errors.py"
    api_text = api_errors.read_text(encoding="utf-8")
    for token in (
        "ErrorKind.INVALID_REQUEST: 400",
        "ErrorKind.NOT_FOUND: 404",
        "ErrorKind.CONFLICT: 409",
        "ErrorKind.INTERNAL: 500",
        "}[exc.kind]",
    ):
        if token not in api_text:
            violations.append(Violation(api_errors, f"semantic ErrorKind transport mapping missing {token!r}"))
    if "isinstance(exc," in api_text:
        violations.append(Violation(api_errors, "HTTP domain-error mapping must use ErrorKind, not a concrete-error tree"))

    for root in (PYTHON_ROOT / "api" / "routes", PYTHON_ROOT / "services"):
        for path in root.rglob("*.py"):
            for failure in _generic_boundary_failures(path):
                violations.append(Violation(path, f"service/API semantics must use FleetDomainError subclasses; {failure}"))
            if root.name == "routes" and "HTTPException" in path.read_text(encoding="utf-8"):
                violations.append(Violation(path, "routes must delegate expected failures to the central domain-error mapper"))
    return violations
