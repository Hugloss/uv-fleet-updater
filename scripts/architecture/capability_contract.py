from __future__ import annotations

from architecture.common import PYTHON_ROOT, Violation


def check_capability_registry_contract() -> list[Violation]:
    violations: list[Violation] = []
    registry = PYTHON_ROOT / "core" / "capabilities.py"
    registry_text = registry.read_text(encoding="utf-8")
    for token in (
        "class CapabilityRegistry", "CAPABILITY_REGISTRY = CapabilityRegistry(_POLICIES)",
        "CapabilityTargetSelector", "CapabilityPrerequisite", "RecipeExecutionPolicy",
    ):
        if token not in registry_text:
            violations.append(Violation(registry, f"capability registry contract missing {token!r}"))

    operation_vocab = PYTHON_ROOT / "core" / "vocabulary" / "operation.py"
    enum_text = operation_vocab.read_text(encoding="utf-8")
    for forbidden in (
        "def fleet_supported(", "def parallel_safe(", "def requires_ready_init(",
        "def accepts_dependency_target(", "def invalidated_results(",
    ):
        if forbidden in enum_text:
            violations.append(Violation(operation_vocab, "OperationAction must remain vocabulary-only; capability policy owns execution semantics"))

    fleet = PYTHON_ROOT / "services" / "fleet.py"
    fleet_text = fleet.read_text(encoding="utf-8")
    for forbidden in (
        "if action is OperationAction.ADOPT_UV", "if action is OperationAction.UPDATE",
        "if action is OperationAction.PREPARE_REVIEW", "action.parallel_safe",
    ):
        if forbidden in fleet_text:
            violations.append(Violation(fleet, "FleetService must consume capability policy instead of action-specific execution dispatch"))

    executor = PYTHON_ROOT / "services" / "capability_executor.py"
    executor_text = executor.read_text(encoding="utf-8")
    if "capability_for(action, target)" not in executor_text or "self._adapters[capability.runner_kind]" not in executor_text:
        violations.append(Violation(executor, "CapabilityExecutor must dispatch through capability runner kind"))

    for removed in (
        PYTHON_ROOT / "integrations" / "product_runner.py",
        PYTHON_ROOT / "services" / "fleet_execution.py",
        PYTHON_ROOT / "services" / "operations.py",
    ):
        if removed.exists():
            violations.append(Violation(removed, "pre-CapabilityExecutor dispatch layer must not return"))

    recipes = PYTHON_ROOT / "integrations" / "recipes.py"
    recipe_text = recipes.read_text(encoding="utf-8")
    for forbidden in ("if recipe is UvRecipeId.", "if target.recipe is UvRecipeId."):
        if forbidden in recipe_text:
            violations.append(Violation(recipes, "ordinary UV recipes must be registry-configured, not switch-dispatched"))

    route = PYTHON_ROOT / "api" / "routes" / "capabilities.py"
    if not route.exists() or "capability_descriptors(fleet_only=True)" not in route.read_text(encoding="utf-8"):
        violations.append(Violation(route, "the browser/API must discover supported capabilities from the backend registry"))
    return violations
