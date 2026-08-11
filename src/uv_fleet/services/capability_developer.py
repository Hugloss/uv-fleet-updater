from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from uv_fleet.core.capability_model import CapabilityDefinition, CapabilityRunnerKind
from uv_fleet.core.capability_registry import capability_by_id
from uv_fleet.core.models.capability import CapabilityTargetKind
from uv_fleet.core.vocabulary import CommandSafety, OperationAction

_DEFINITION_OWNERS: dict[CapabilityRunnerKind, str] = {
    CapabilityRunnerKind.ENGINE: "src/uv_fleet/core/capability_engine_definitions.py",
    CapabilityRunnerKind.CAMPAIGN: "src/uv_fleet/core/capability_campaign_definitions.py",
    CapabilityRunnerKind.RECIPE: "src/uv_fleet/core/capability_recipe_definitions.py",
    CapabilityRunnerKind.MIGRATION: "src/uv_fleet/core/capability_migration_definitions.py",
}
_IMPLEMENTATION_OWNERS: dict[CapabilityRunnerKind, str] = {
    CapabilityRunnerKind.ENGINE: "src/uv_fleet/engine/runner.py",
    CapabilityRunnerKind.CAMPAIGN: "src/uv_fleet/integrations/campaigns.py",
    CapabilityRunnerKind.RECIPE: "src/uv_fleet/integrations/recipes.py",
    CapabilityRunnerKind.MIGRATION: "src/uv_fleet/integrations/migration.py",
}
_ADAPTER_OWNER = "src/uv_fleet/services/capability_adapters.py"
_SELECTOR_OWNER = "src/uv_fleet/services/target_selection.py"
_API_OWNER = "src/uv_fleet/api/routes/capabilities.py"


@dataclass(frozen=True, slots=True)
class CapabilityScaffoldRequest:
    capability_id: str
    action: OperationAction
    runner_kind: CapabilityRunnerKind
    label: str
    description: str
    target_kind: CapabilityTargetKind = CapabilityTargetKind.NONE
    safety: CommandSafety = CommandSafety.READ_ONLY


@dataclass(frozen=True, slots=True)
class CapabilityScaffoldPacket:
    definition_owner: str
    implementation_owner: str
    definition_snippet: str
    test_snippet: str
    checklist: tuple[str, ...]

    def render(self) -> str:
        checklist = "\n".join(f"- {item}" for item in self.checklist)
        return (
            "CAPABILITY GOLDEN PATH\n\n"
            f"Definition owner:     {self.definition_owner}\n"
            f"Implementation owner: {self.implementation_owner}\n"
            f"Adapter family:       {_ADAPTER_OWNER}\n"
            f"Target selection:     {_SELECTOR_OWNER}\n"
            f"API exposure:         {_API_OWNER}\n\n"
            "DEFINITION SNIPPET\n"
            "------------------\n"
            f"{self.definition_snippet}\n\n"
            "TEST SKELETON\n"
            "-------------\n"
            f"{self.test_snippet}\n\n"
            "CHECKLIST\n"
            "---------\n"
            f"{checklist}\n"
        )

    def write(self, output: Path) -> tuple[Path, Path, Path]:
        output.mkdir(parents=True, exist_ok=True)
        definition_path = output / "capability_definition.py"
        test_path = output / "test_capability.py"
        guide_path = output / "IMPLEMENTATION.md"
        definition_path.write_text(self.definition_snippet + "\n", encoding="utf-8")
        test_path.write_text(self.test_snippet + "\n", encoding="utf-8")
        guide_path.write_text(self.render(), encoding="utf-8")
        return definition_path, test_path, guide_path


def describe_capability(capability_id: str) -> str:
    capability = capability_by_id(capability_id)
    return _render_capability(capability)


def scaffold_capability(request: CapabilityScaffoldRequest) -> CapabilityScaffoldPacket:
    definition_owner = _DEFINITION_OWNERS[request.runner_kind]
    implementation_owner = _IMPLEMENTATION_OWNERS[request.runner_kind]
    definition = _definition_snippet(request)
    test = _test_snippet(request)
    checklist = (
        f"Paste/adapt the definition in {definition_owner}; do not move runtime adapter code into core.",
        f"Implement behavior in {implementation_owner}; reuse the existing {request.runner_kind.value} adapter family when possible.",
        f"Add a new selector in {_SELECTOR_OWNER} only if the existing selector vocabulary cannot express target admission.",
        "Do not add capability-specific branches to FleetService, FleetRunManager, or frontend concurrency controllers.",
        "Run `uv run uv-fleet dev capability show <id>` after registration to verify the resolved ownership path.",
        "Run `make architecture`, `make generate`, and the focused tests before finishing.",
    )
    return CapabilityScaffoldPacket(
        definition_owner=definition_owner,
        implementation_owner=implementation_owner,
        definition_snippet=definition,
        test_snippet=test,
        checklist=checklist,
    )


def _render_capability(capability: CapabilityDefinition) -> str:
    return "\n".join(
        (
            f"Capability:          {capability.capability_id}",
            f"Action:              {capability.action.value}",
            f"Runner family:       {capability.runner_kind.value}",
            f"Target kind:         {capability.target_kind.value}",
            f"Safety:              {capability.safety.value}",
            f"Definition owner:    {_DEFINITION_OWNERS[capability.runner_kind]}",
            f"Implementation:      {_IMPLEMENTATION_OWNERS[capability.runner_kind]}",
            f"Adapter resolver:    {_ADAPTER_OWNER}",
            f"Target selection:    {_SELECTOR_OWNER}",
            f"API projection:      {_API_OWNER}",
            "Safety boundary:     ExecutionCommitBoundary -> Journal",
            "Read authority:      JournalReadView -> pure projections",
        )
    )


def _definition_snippet(request: CapabilityScaffoldRequest) -> str:
    return "\n".join(
        (
            "CapabilityDefinition(",
            f'    capability_id="{request.capability_id}",',
            f"    action=OperationAction.{request.action.name},",
            f'    label="{request.label}",',
            f'    description="{request.description}",',
            f"    runner_kind=CapabilityRunnerKind.{request.runner_kind.name},",
            f"    target_kind=CapabilityTargetKind.{request.target_kind.name},",
            f"    safety=CommandSafety.{request.safety.name},",
            "    # Add selector/prerequisites/invalidation only when the domain rule requires them.",
            ")",
        )
    )


def _test_snippet(request: CapabilityScaffoldRequest) -> str:
    return "\n".join(
        (
            "from uv_fleet.core.capability_registry import capability_by_id",
            "",
            "",
            f"def test_{request.capability_id.replace('-', '_').replace(':', '_')}_is_registered() -> None:",
            f'    capability = capability_by_id("{request.capability_id}")',
            f'    assert capability.capability_id == "{request.capability_id}"',
            f'    assert capability.action.value == "{request.action.value}"',
        )
    )
