from __future__ import annotations

import pytest

from uv_fleet.core.capability_model import CapabilityPrerequisite, CapabilityRunnerKind, CapabilityTargetSelector
from uv_fleet.core.capability_registry import (
    CapabilityRegistry,
    capability_definitions,
    capability_info,
    capability_for,
    recipe_capability,
)
from uv_fleet.core.models.capability import CapabilityTargetKind
from uv_fleet.core.vocabulary import OperationAction, UvRecipeId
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
    assert recipe.target_kind is CapabilityTargetKind.RECIPE
    assert migration.runner_kind is CapabilityRunnerKind.MIGRATION
    assert migration.requires_uv_project is False


def test_every_uv_recipe_is_defined_by_one_capability() -> None:
    policies = [recipe_capability(recipe) for recipe in UvRecipeId]
    assert {policy.recipe for policy in policies} == set(UvRecipeId)
    assert len({policy.capability_id for policy in policies}) == len(UvRecipeId)
    assert recipe_capability(UvRecipeId.AUDIT).produces_security_findings is True
    assert recipe_capability(UvRecipeId.SBOM).produces_sbom is True


def test_public_capability_catalog_is_backend_driven() -> None:
    descriptors = capability_info(fleet_only=True)
    ids = {item.capability_id for item in descriptors}
    assert "initialize" in ids
    assert "dependency-update" in ids
    assert "recipe:audit" in ids
    assert "adopt-uv" in ids
    assert "git-ready" not in ids


def test_recipe_definition_filters_are_registry_owned() -> None:
    from uv_fleet.core.capability_registry import recipe_capability_definitions

    configurable = recipe_capability_definitions(configurable=True)
    fixed = recipe_capability_definitions(configurable=False)

    assert [item.recipe for item in configurable] == [UvRecipeId.RUN_TASK]
    assert UvRecipeId.RUN_TASK not in {item.recipe for item in fixed}
    assert len(capability_definitions()) > len(configurable) + len(fixed)


def test_registry_rejects_duplicate_capability_ids() -> None:
    definitions = capability_definitions()

    with pytest.raises(ValueError, match="Capability IDs must be unique"):
        CapabilityRegistry((*definitions, definitions[0]))


def test_registry_rejects_missing_recipe_definition() -> None:
    definitions = tuple(
        item for item in capability_definitions()
        if item.recipe is not UvRecipeId.AUDIT
    )

    with pytest.raises(ValueError, match="Every UV recipe"):
        CapabilityRegistry(definitions)
