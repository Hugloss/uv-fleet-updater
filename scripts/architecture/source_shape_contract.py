from __future__ import annotations

import ast
from pathlib import Path

from architecture.common import PYTHON_ROOT, ROOT, UX_ROOT, Violation

PYTHON_SOURCE_MAX = 600
PYTHON_TEST_MAX = 600
PYTHON_FUNCTION_MAX = 70
PYTHON_CLASS_MAX = 220
UX_SOURCE_MAX = 600
UX_TEST_MAX = 600
CSS_MAX = 600
SHELL_SOURCE_MAX = 600


def _physical_lines(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def check_file_sizes() -> list[Violation]:
    violations: list[Violation] = []
    python_sources = list(PYTHON_ROOT.rglob("*.py")) + list((ROOT / "scripts").glob("*.py"))
    for path in python_sources:
        if _physical_lines(path) > PYTHON_SOURCE_MAX:
            violations.append(Violation(path, f"Python source exceeds {PYTHON_SOURCE_MAX} lines"))
    for path in (ROOT / "tests").rglob("*.py"):
        if _physical_lines(path) > PYTHON_TEST_MAX:
            violations.append(Violation(path, f"Python test exceeds {PYTHON_TEST_MAX} lines"))
    for path in [*ROOT.glob("*.sh"), *(ROOT / "scripts").glob("*.sh")]:
        if _physical_lines(path) > SHELL_SOURCE_MAX:
            violations.append(Violation(path, f"Shell source exceeds {SHELL_SOURCE_MAX} lines"))
    for path in UX_ROOT.rglob("*"):
        if path.suffix not in {".ts", ".tsx", ".css"} or "generated" in path.parts:
            continue
        limit = CSS_MAX if path.suffix == ".css" else UX_TEST_MAX if ".test." in path.name else UX_SOURCE_MAX
        if _physical_lines(path) > limit:
            violations.append(Violation(path, f"Frontend source exceeds {limit} lines"))
    return violations


def _node_span(node: ast.AST) -> int:
    start = getattr(node, "lineno", 0)
    end = getattr(node, "end_lineno", start)
    return max(0, end - start + 1)


def check_python_shapes() -> list[Violation]:
    violations: list[Violation] = []
    python_sources = list(PYTHON_ROOT.rglob("*.py")) + list((ROOT / "scripts").glob("*.py"))
    for path in python_sources:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                span = _node_span(node)
                if span > PYTHON_FUNCTION_MAX:
                    violations.append(
                        Violation(path, f"Function {node.name!r} exceeds {PYTHON_FUNCTION_MAX} lines ({span})")
                    )
            if isinstance(node, ast.ClassDef):
                span = _node_span(node)
                if span > PYTHON_CLASS_MAX:
                    violations.append(
                        Violation(path, f"Class {node.name!r} exceeds {PYTHON_CLASS_MAX} lines ({span})")
                    )
    return violations
