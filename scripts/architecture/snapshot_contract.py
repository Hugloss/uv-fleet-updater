from __future__ import annotations

from architecture.common import PYTHON_ROOT, Violation


def check_snapshot_projection_contract() -> list[Violation]:
    """Projection builders own derived semantics; Pydantic models own structural shape."""
    violations: list[Violation] = []

    from uv_fleet.core.models.fleet import FleetSnapshot, FleetSummary
    from uv_fleet.core.models.provenance import FleetSnapshotProvenance
    from uv_fleet.core.models.run import FleetRunDetail

    if "outcome" in FleetRunDetail.model_fields or "outcome" not in FleetRunDetail.model_computed_fields:
        violations.append(Violation(PYTHON_ROOT / "core" / "models" / "run.py", "FleetRunDetail outcome must remain a computed projection"))
    if {"latest_init_fleet_run", "latest_update_fleet_run"} & set(FleetSnapshot.model_fields):
        violations.append(Violation(PYTHON_ROOT / "core" / "models" / "fleet.py", "FleetSnapshot must use generic latest_fleet_runs"))
    if "latest_update_fleet_run_id" in FleetSummary.model_fields:
        violations.append(Violation(PYTHON_ROOT / "core" / "models" / "fleet.py", "FleetSummary must not restore a special latest Update run ID"))
    provenance_fields = set(FleetSnapshotProvenance.model_fields)
    if not {"durable_revision", "journal_revision", "latest_fleet_run_ids"} <= provenance_fields:
        violations.append(Violation(PYTHON_ROOT / "core" / "models" / "provenance.py", "snapshot provenance must retain durable/journal revisions plus generic latest-run lineage"))

    projection_root = PYTHON_ROOT / "core" / "projections"
    model_path = PYTHON_ROOT / "core" / "models" / "fleet.py"
    fleet_service = PYTHON_ROOT / "services" / "fleet.py"
    projection_text = "\n".join(path.read_text(encoding="utf-8") for path in projection_root.glob("*.py"))
    for token in (
        "def readiness_from_init(", "def build_operation_state(", "def build_fleet_repository(",
        "def build_fleet_summary(", "class FleetProjectionContext", "def build_fleet_snapshot(",
        "durable_revision", "journal_revision", "latest_fleet_runs",
    ):
        if token not in projection_text:
            violations.append(Violation(projection_root, f"canonical read-model projection missing {token!r}"))

    model_text = model_path.read_text(encoding="utf-8")
    for forbidden in ("validate_explanation_projection", "validate_current_projection", "validate_derived_read_model"):
        if forbidden in model_text:
            violations.append(Violation(model_path, f"models must not re-run projection semantics: {forbidden}"))
    for required in ("validate_operation_projection_lineage", "validate_scope_shape", "validate_repository_membership", "validate_run_references", "validate_generation_time_lineage", "latest_fleet_runs: list[FleetRunDetail]"):
        if required not in model_text:
            violations.append(Violation(model_path, f"structural snapshot guard missing {required!r}"))

    fleet_text = fleet_service.read_text(encoding="utf-8")
    for required in ("state = self._state.read_view()", "return build_fleet_snapshot(", "durable_revision=state.durable_revision", "repository_view(entry, state.journal)"):
        if required not in fleet_text:
            violations.append(Violation(fleet_service, f"FleetService pinned projection missing {required!r}"))
    if "return FleetSnapshot(" in fleet_text:
        violations.append(Violation(fleet_service, "FleetService must not independently assemble FleetSnapshot"))

    repository_model = PYTHON_ROOT / "core" / "models" / "repository.py"
    if "self.repository_id != expected" not in repository_model.read_text(encoding="utf-8"):
        violations.append(Violation(repository_model, "repository identity must reject explicit IDs that drift from canonical path"))
    return violations
