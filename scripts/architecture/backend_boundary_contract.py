from __future__ import annotations

import ast
from pathlib import Path

from architecture.common import PYTHON_ROOT, Violation


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def check_backend_boundaries() -> list[Violation]:
    violations: list[Violation] = []
    forbidden = {
        "core": ("uv_fleet.api", "uv_fleet.services", "uv_fleet.runtime", "uv_fleet.integrations"),
        "integrations": ("uv_fleet.api", "uv_fleet.services", "uv_fleet.runtime"),
        "runtime": ("uv_fleet.api", "uv_fleet.services"),
        "services": ("uv_fleet.api",),
    }
    for layer, prefixes in forbidden.items():
        for path in (PYTHON_ROOT / layer).rglob("*.py"):
            for module in _imported_modules(path):
                if module.startswith(prefixes):
                    violations.append(Violation(path, f"{layer} layer must not import {module}"))
    return violations
