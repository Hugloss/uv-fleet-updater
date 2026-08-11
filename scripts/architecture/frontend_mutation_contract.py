from __future__ import annotations

import re

from architecture.common import UX_ROOT, Violation

WRITE_METHODS = (
    "createWorkflow",
    "updateWorkflow",
    "deleteWorkflow",
    "startWorkflow",
    "startFleetRun",
    "cancelFleetRun",
    "excludeRepository",
    "includeRepository",
    "addLocation",
    "removeLocation",
)


def check_frontend_mutation_contract() -> list[Violation]:
    violations: list[Violation] = []
    api_client = UX_ROOT / "domain" / "api" / "ApiClient.ts"
    api_text = api_client.read_text(encoding="utf-8")
    for method in WRITE_METHODS:
        signature = re.search(rf"\b{method}\([^;]+;", api_text)
        if signature is None or "WriteCommandResult<" not in signature.group(0):
            violations.append(Violation(api_client, f"write method {method} must return WriteCommandResult<T>"))

    for path in (UX_ROOT / "features").rglob("hooks/*.ts"):
        text = path.read_text(encoding="utf-8")
        if not any(f"client.{method}(" in text for method in WRITE_METHODS):
            continue
        if re.search(r"\btry\s*\{", text):
            violations.append(Violation(path, "mutation hooks must consume WriteCommandResult instead of owning try/catch"))
    return violations


