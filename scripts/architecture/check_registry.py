from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Callable

import architecture
from architecture.common import Violation
from uv_fleet.services.architecture_rules import ARCHITECTURE_RULES, ArchitectureRule

ArchitectureCheck = Callable[[], list[Violation]]


def registered_checks() -> tuple[tuple[ArchitectureRule, ArchitectureCheck], ...]:
    functions, helpers = _discover_check_functions()
    registered: list[tuple[ArchitectureRule, ArchitectureCheck]] = []
    missing: list[str] = []
    for rule in ARCHITECTURE_RULES:
        check = functions.get(rule.check_name)
        if check is None:
            missing.append(rule.check_name)
            continue
        registered.append((rule, check))
    if missing:
        raise RuntimeError("Architecture rule(s) have no executable check: " + ", ".join(sorted(missing)))
    unregistered = sorted(set(functions) - {rule.check_name for rule in ARCHITECTURE_RULES} - helpers)
    unexpected = unregistered
    if unexpected:
        raise RuntimeError("Executable architecture checks have no rule metadata: " + ", ".join(unexpected))
    return tuple(registered)


def _discover_check_functions() -> tuple[dict[str, ArchitectureCheck], set[str]]:
    functions: dict[str, ArchitectureCheck] = {}
    helpers: set[str] = set()
    prefix = architecture.__name__ + "."
    for module_info in pkgutil.iter_modules(architecture.__path__, prefix):
        if not module_info.name.endswith("_contract"):
            continue
        module = importlib.import_module(module_info.name)
        helpers.update(getattr(module, "ARCHITECTURE_HELPERS", set()))
        for name, value in vars(module).items():
            if name.startswith("check_") and callable(value):
                functions.setdefault(name, value)
    return functions, helpers
