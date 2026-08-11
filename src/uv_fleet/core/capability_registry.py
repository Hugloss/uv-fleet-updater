from __future__ import annotations

from uv_fleet.core.capability_campaign_definitions import CAMPAIGN_CAPABILITIES
from uv_fleet.core.capability_engine_definitions import ENGINE_CAPABILITIES
from uv_fleet.core.capability_migration_definitions import MIGRATION_CAPABILITIES
from uv_fleet.core.capability_model import CapabilityDefinition, ResolvedCapabilityIntent
from uv_fleet.core.capability_recipe_definitions import RECIPE_CAPABILITIES
from uv_fleet.core.errors import CapabilityUnavailable
from uv_fleet.core.models.capability import CapabilityInfo, CapabilityTargetKind
from uv_fleet.core.models.target import (
    DependencyGroupTarget,
    DependencyTarget,
    MigrationTarget,
    OperationTarget,
    PythonTarget,
    UvRecipeTarget,
)
from uv_fleet.core.vocabulary import OperationAction, UvRecipeId

CAPABILITY_DEFINITIONS: tuple[CapabilityDefinition, ...] = (
    *ENGINE_CAPABILITIES,
    *CAMPAIGN_CAPABILITIES,
    *RECIPE_CAPABILITIES,
    *MIGRATION_CAPABILITIES,
)


class CapabilityRegistry:
    def __init__(self, definitions: tuple[CapabilityDefinition, ...]) -> None:
        self._definitions = definitions
        ids = [item.capability_id for item in definitions]
        if len(ids) != len(set(ids)):
            raise ValueError("Capability IDs must be unique")
        recipe_ids = [item.recipe for item in definitions if item.recipe is not None]
        if set(recipe_ids) != set(UvRecipeId) or len(recipe_ids) != len(set(recipe_ids)):
            raise ValueError("Every UV recipe must have exactly one capability definition")

    def definitions(self) -> tuple[CapabilityDefinition, ...]:
        return self._definitions

    def by_id(self, capability_id: str) -> CapabilityDefinition:
        matches = [item for item in self._definitions if item.capability_id == capability_id]
        if len(matches) != 1:
            raise CapabilityUnavailable(f"Unknown capability: {capability_id}")
        return matches[0]

    def public_info(self, *, fleet_only: bool = False) -> list[CapabilityInfo]:
        return [
            item.public_info()
            for item in self._definitions
            if not fleet_only or item.fleet_supported
        ]

    def recipe_definitions(self, *, configurable: bool | None = None) -> list[CapabilityDefinition]:
        definitions = [item for item in self._definitions if item.recipe is not None]
        if configurable is None:
            return definitions
        return [item for item in definitions if item.user_configurable is configurable]

    def recipe(self, recipe: UvRecipeId) -> CapabilityDefinition:
        matches = [item for item in self.recipe_definitions() if item.recipe is recipe]
        if len(matches) != 1:
            raise CapabilityUnavailable(f"Capability registry invariant violated for recipe {recipe.value}")
        return matches[0]

    def resolve(self, action: OperationAction, target: OperationTarget | None = None) -> CapabilityDefinition:
        kind = target_kind(target)
        candidates = [
            item for item in self._definitions
            if item.action is action and item.target_kind is kind
        ]
        if isinstance(target, UvRecipeTarget):
            candidates = [item for item in candidates if item.recipe is target.recipe]
        if len(candidates) != 1:
            target_label = getattr(target, "kind", None) or "none"
            raise CapabilityUnavailable(
                f"Unsupported operation capability: action={action.value}, target={target_label}"
            )
        return candidates[0]

    def resolve_intent(
        self, action: OperationAction, target: OperationTarget | None = None
    ) -> ResolvedCapabilityIntent:
        return ResolvedCapabilityIntent(
            definition=self.resolve(action, target),
            action=action,
            target=target,
        )

    def fleet_actions(self) -> frozenset[OperationAction]:
        return frozenset(item.action for item in self._definitions if item.fleet_supported)

    def invalidates(self, later_action: OperationAction, earlier_action: OperationAction) -> bool:
        return any(
            earlier_action in item.invalidates
            for item in self._definitions
            if item.action is later_action
        )


CAPABILITY_REGISTRY = CapabilityRegistry(CAPABILITY_DEFINITIONS)


def capability_definitions() -> tuple[CapabilityDefinition, ...]:
    return CAPABILITY_REGISTRY.definitions()


def capability_info(*, fleet_only: bool = False) -> list[CapabilityInfo]:
    return CAPABILITY_REGISTRY.public_info(fleet_only=fleet_only)


def capability_by_id(capability_id: str) -> CapabilityDefinition:
    return CAPABILITY_REGISTRY.by_id(capability_id)


def recipe_capability_definitions(*, configurable: bool | None = None) -> list[CapabilityDefinition]:
    return CAPABILITY_REGISTRY.recipe_definitions(configurable=configurable)


def recipe_capability(recipe: UvRecipeId) -> CapabilityDefinition:
    return CAPABILITY_REGISTRY.recipe(recipe)


def target_kind(target: OperationTarget | None) -> CapabilityTargetKind:
    if target is None:
        return CapabilityTargetKind.NONE
    if isinstance(target, DependencyTarget):
        return CapabilityTargetKind.DEPENDENCY
    if isinstance(target, DependencyGroupTarget):
        return CapabilityTargetKind.DEPENDENCY_GROUP
    if isinstance(target, PythonTarget):
        return CapabilityTargetKind.PYTHON
    if isinstance(target, UvRecipeTarget):
        return CapabilityTargetKind.RECIPE
    if isinstance(target, MigrationTarget):
        return CapabilityTargetKind.MIGRATION
    raise TypeError(f"Unknown operation target: {type(target)!r}")


def capability_for(action: OperationAction, target: OperationTarget | None = None) -> CapabilityDefinition:
    return CAPABILITY_REGISTRY.resolve(action, target)


def resolve_capability_intent(
    action: OperationAction, target: OperationTarget | None = None
) -> ResolvedCapabilityIntent:
    return CAPABILITY_REGISTRY.resolve_intent(action, target)


def validate_operation_intent(action: OperationAction, target: OperationTarget | None) -> None:
    capability_for(action, target)


def fleet_supported_actions() -> frozenset[OperationAction]:
    return CAPABILITY_REGISTRY.fleet_actions()


def action_invalidates(later_action: OperationAction, earlier_action: OperationAction) -> bool:
    return CAPABILITY_REGISTRY.invalidates(later_action, earlier_action)
