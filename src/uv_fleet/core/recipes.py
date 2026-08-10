from __future__ import annotations

from uv_fleet.core.capabilities import recipe_capability, recipe_capability_policies
from uv_fleet.core.models.enums import UvRecipeId
from uv_fleet.core.models.recipe import UvRecipeSpec


def _model(recipe: UvRecipeId) -> UvRecipeSpec:
    descriptor = recipe_capability(recipe).descriptor
    assert descriptor.safety is not None
    return UvRecipeSpec(
        capability_id=descriptor.capability_id,
        recipe=recipe,
        label=descriptor.label,
        description=descriptor.description,
        safety=descriptor.safety,
        parallel_safe=descriptor.parallel_safe,
        requires_uv_project=descriptor.requires_uv_project,
        produces_security_findings=descriptor.produces_security_findings,
        produces_sbom=descriptor.produces_sbom,
    )


def recipe_specs() -> list[UvRecipeSpec]:
    return [
        _model(policy.descriptor.recipe)
        for policy in recipe_capability_policies()
        if policy.descriptor.recipe is not None
    ]


def recipe_spec(recipe: UvRecipeId) -> UvRecipeSpec:
    return _model(recipe)
