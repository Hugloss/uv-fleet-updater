from __future__ import annotations

from architecture.common import PYTHON_ROOT, Violation


def check_policy_provenance_contract() -> list[Violation]:
    from uv_fleet.core.models.operation import OperationReport
    from uv_fleet.core.models.policy import PolicySnapshot, PolicySources, PolicyValues
    from uv_fleet.core.models.provenance import FleetSnapshotProvenance, OperationProvenance, SnapshotOperationSource
    from uv_fleet.core.models.run import FleetRunEvent, FleetRunState

    violations: list[Violation] = []
    operation_path = PYTHON_ROOT / "core" / "models" / "operation.py"
    policy_path = PYTHON_ROOT / "core" / "models" / "policy.py"
    provenance_path = PYTHON_ROOT / "core" / "models" / "provenance.py"
    engine_policy_path = PYTHON_ROOT / "engine" / "project.py"
    reporting_path = PYTHON_ROOT / "engine" / "reporting.py"

    if OperationReport.model_fields["policy"].annotation != PolicySnapshot | None:
        violations.append(Violation(operation_path, "OperationReport.policy must be the canonical PolicySnapshot"))
    if "policy_id" not in OperationProvenance.model_fields:
        violations.append(Violation(provenance_path, "operation provenance must bind the effective policy_id"))
    if "policy_id" not in SnapshotOperationSource.model_fields:
        violations.append(Violation(provenance_path, "snapshot operation sources must expose policy_id"))
    if "policy_ids" not in FleetSnapshotProvenance.model_fields:
        violations.append(Violation(provenance_path, "fleet snapshot provenance must list source policy_ids"))
    if "policy_ids" in FleetRunState.model_fields:
        violations.append(Violation(PYTHON_ROOT / "core" / "models" / "run.py", "fleet run state must not duplicate operation policy_ids"))
    if "policy_id" in FleetRunEvent.model_fields:
        violations.append(Violation(PYTHON_ROOT / "core" / "models" / "run.py", "run events must reference operation_id instead of copying policy_id"))

    for model in (PolicyValues, PolicySources):
        optional_defaults = [name for name, field in model.model_fields.items() if not field.is_required()]
        if optional_defaults:
            violations.append(Violation(policy_path, f"{model.__name__} must be fully explicit; defaults found: {', '.join(optional_defaults)}"))
    if set(PolicyValues.model_fields) != set(PolicySources.model_fields):
        violations.append(Violation(policy_path, "PolicyValues and PolicySources must have identical fields"))

    policy_text = policy_path.read_text(encoding="utf-8")
    for token in ("validate_policy_id", 'stable_id("policy"', "PolicySources", "PolicyValues"):
        if token not in policy_text:
            violations.append(Violation(policy_path, f"policy provenance is missing canonical token {token}"))

    engine_text = engine_policy_path.read_text(encoding="utf-8")
    for token in ("def policy_snapshot(", "PolicySnapshot(", "PolicySources(", "PolicyValues(", 'stable_id("policy"'):
        if token not in engine_text:
            violations.append(Violation(engine_policy_path, f"native engine policy binding missing {token!r}"))
    if "policy_id=policy.policy_id" not in reporting_path.read_text(encoding="utf-8"):
        violations.append(Violation(reporting_path, "native engine provenance must bind the effective policy ID"))
    return violations
