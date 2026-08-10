from __future__ import annotations

from uv_fleet.core.capabilities import (
    CapabilityPrerequisite,
    CapabilityRunnerKind,
    CapabilityTargetSelector,
    capability_descriptors,
    capability_for,
    recipe_capability,
)
from uv_fleet.core.models.capability import CapabilityTargetKind
from uv_fleet.core.models.enums import OperationAction, UvRecipeId
from uv_fleet.core.models.target import DependencyTarget, MigrationTarget, UvRecipeTarget


def test_registry_resolves_execution_policy_from_typed_intent() -> None:
    generic = capability_for(OperationAction.PLAN)
    targeted = capability_for(OperationAction.PLAN, DependencyTarget(package="HTTP_X"))
    recipe = capability_for(OperationAction.RECIPE, UvRecipeTarget(recipe=UvRecipeId.AUDIT))
    migration = capability_for(OperationAction.ADOPT_UV, MigrationTarget())

    assert generic.capability_id == "plan"
    assert targeted.capability_id == "dependency-plan"
    assert targeted.selector is CapabilityTargetSelector.DEPENDENCY_USAGE
    assert CapabilityPrerequisite.READY_INIT in targeted.prerequisites
    assert recipe.runner_kind is CapabilityRunnerKind.RECIPE
    assert recipe.descriptor.target_kind is CapabilityTargetKind.RECIPE
    assert migration.runner_kind is CapabilityRunnerKind.MIGRATION
    assert migration.descriptor.requires_uv_project is False


def test_every_uv_recipe_is_defined_by_one_capability() -> None:
    policies = [recipe_capability(recipe) for recipe in UvRecipeId]
    assert {policy.descriptor.recipe for policy in policies} == set(UvRecipeId)
    assert len({policy.capability_id for policy in policies}) == len(UvRecipeId)
    assert recipe_capability(UvRecipeId.AUDIT).descriptor.produces_security_findings is True
    assert recipe_capability(UvRecipeId.SBOM).descriptor.produces_sbom is True


def test_public_capability_catalog_is_backend_driven() -> None:
    descriptors = capability_descriptors(fleet_only=True)
    ids = {item.capability_id for item in descriptors}
    assert "initialize" in ids
    assert "dependency-update" in ids
    assert "recipe:audit" in ids
    assert "adopt-uv" in ids
    assert "git-ready" not in ids
