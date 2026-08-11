from __future__ import annotations

from architecture.common import PYTHON_ROOT, Violation


def check_capability_registry_contract() -> list[Violation]:
    violations: list[Violation] = []
    model = PYTHON_ROOT / "core" / "capability_model.py"
    registry = PYTHON_ROOT / "core" / "capability_registry.py"
    model_text = model.read_text(encoding="utf-8")
    registry_text = registry.read_text(encoding="utf-8")

    for token in (
        "class CapabilityDefinition", "class CapabilityRunnerKind", "class CapabilityTargetSelector",
        "class CapabilityPrerequisite", "class RecipeExecutionPolicy",
    ):
        if token not in model_text:
            violations.append(Violation(model, f"capability model contract missing {token!r}"))
    for token in (
        "class CapabilityRegistry", "CAPABILITY_REGISTRY = CapabilityRegistry(CAPABILITY_DEFINITIONS)",
        "ENGINE_CAPABILITIES", "CAMPAIGN_CAPABILITIES", "RECIPE_CAPABILITIES", "MIGRATION_CAPABILITIES",
        "def capability_for(", "def capability_by_id(", "def recipe_capability(", "def action_invalidates(",
    ):
        if token not in registry_text:
            violations.append(Violation(registry, f"capability registry contract missing {token!r}"))

    definition_owners = {
        "engine": PYTHON_ROOT / "core" / "capability_engine_definitions.py",
        "campaign": PYTHON_ROOT / "core" / "capability_campaign_definitions.py",
        "recipe": PYTHON_ROOT / "core" / "capability_recipe_definitions.py",
        "migration": PYTHON_ROOT / "core" / "capability_migration_definitions.py",
    }
    for name, path in definition_owners.items():
        if not path.exists() or f"{name.upper()}_CAPABILITIES" not in path.read_text(encoding="utf-8"):
            violations.append(Violation(path, f"narrow {name} capability-definition owner is missing"))

    for path in definition_owners.values():
        text = path.read_text(encoding="utf-8")
        for forbidden in ("uv_fleet.services", "uv_fleet.integrations", "uv_fleet.engine"):
            if forbidden in text:
                violations.append(Violation(path, "capability definitions must remain domain-only; adapters/effects must not be colocated in core"))

    developer = PYTHON_ROOT / "services" / "capability_developer.py"
    developer_text = developer.read_text(encoding="utf-8")
    for token in (
        "def describe_capability(",
        "def scaffold_capability(",
        "CAPABILITY GOLDEN PATH",
        "ExecutionCommitBoundary -> Journal",
        "do not move runtime adapter code into core",
    ):
        if token not in developer_text:
            violations.append(Violation(developer, f"capability developer golden path missing {token!r}"))

    operation_vocab = PYTHON_ROOT / "core" / "vocabulary" / "operation.py"
    enum_text = operation_vocab.read_text(encoding="utf-8")
    for forbidden in (
        "def fleet_supported(", "def parallel_safe(", "def requires_ready_init(",
        "def accepts_dependency_target(", "def invalidated_results(",
    ):
        if forbidden in enum_text:
            violations.append(Violation(operation_vocab, "OperationAction must remain vocabulary-only; capability definitions own execution semantics"))

    fleet = PYTHON_ROOT / "services" / "fleet.py"
    fleet_text = fleet.read_text(encoding="utf-8")
    target_selection = PYTHON_ROOT / "services" / "target_selection.py"
    admission = PYTHON_ROOT / "services" / "capability_admission.py"
    for path, required in (
        (target_selection, "class FleetTargetSelector"),
        (admission, "class FleetCapabilityAdmission"),
    ):
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        if required not in text:
            violations.append(Violation(path, f"capability ownership module missing {required!r}"))
    for forbidden in ("_select_targets", "CapabilityTargetSelector", "CapabilityPrerequisite", "readiness_from_init"):
        if forbidden in fleet_text:
            violations.append(Violation(fleet, f"FleetService must delegate capability targeting/admission; forbids {forbidden!r}"))

    executor = PYTHON_ROOT / "services" / "capability_executor.py"
    executor_text = executor.read_text(encoding="utf-8")
    if "resolve_capability_intent(action, target)" not in executor_text or "self._adapters.resolve(intent.definition)" not in executor_text:
        violations.append(Violation(executor, "CapabilityExecutor must dispatch through the typed adapter resolver"))
    if "CapabilityRunnerKind" in executor_text:
        violations.append(Violation(executor, "CapabilityExecutor must not depend on runner-kind vocabulary"))

    combined = model_text + registry_text + "\n".join(path.read_text(encoding="utf-8") for path in definition_owners.values())
    for forbidden in ("class CapabilityPolicy", "class CapabilityDescriptor"):
        if forbidden in combined:
            violations.append(Violation(model, "capability metadata and execution policy must remain one CapabilityDefinition"))

    recipes = PYTHON_ROOT / "integrations" / "recipes.py"
    recipe_text = recipes.read_text(encoding="utf-8")
    for forbidden in ("if recipe is UvRecipeId.", "if target.recipe is UvRecipeId."):
        if forbidden in recipe_text:
            violations.append(Violation(recipes, "ordinary UV recipes must be registry-configured, not switch-dispatched"))

    route = PYTHON_ROOT / "api" / "routes" / "capabilities.py"
    if not route.exists() or "capability_info(fleet_only=True)" not in route.read_text(encoding="utf-8"):
        violations.append(Violation(route, "the browser/API must discover supported capabilities from the backend registry"))
    return violations
