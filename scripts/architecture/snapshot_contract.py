from __future__ import annotations

from architecture.common import PYTHON_ROOT, Violation


def check_snapshot_projection_contract() -> list[Violation]:
    violations: list[Violation] = []

    from uv_fleet.core.models.fleet import FleetSnapshot, FleetSummary
    from uv_fleet.core.models.provenance import FleetSnapshotProvenance
    from uv_fleet.core.models.run import FleetRunDetail

    if "outcome" in FleetRunDetail.model_fields or "outcome" not in FleetRunDetail.model_computed_fields:
        violations.append(Violation(PYTHON_ROOT / "core" / "models" / "run.py", "FleetRunDetail outcome must remain a computed projection"))
    forbidden_snapshot_fields = {"latest_init_fleet_run", "latest_update_fleet_run"}
    if forbidden_snapshot_fields & set(FleetSnapshot.model_fields):
        violations.append(Violation(PYTHON_ROOT / "core" / "models" / "fleet.py", "FleetSnapshot must use generic latest_fleet_runs, not action-specific run fields"))
    if "latest_update_fleet_run_id" in FleetSummary.model_fields:
        violations.append(Violation(PYTHON_ROOT / "core" / "models" / "fleet.py", "FleetSummary must not restore a special latest Update run ID"))
    provenance_fields = set(FleetSnapshotProvenance.model_fields)
    if not {"state_revision", "journal_revision", "latest_fleet_run_ids"} <= provenance_fields:
        violations.append(Violation(PYTHON_ROOT / "core" / "models" / "provenance.py", "snapshot provenance must retain state/journal revisions plus generic latest-run lineage"))
    if {"latest_init_fleet_run_id", "latest_update_fleet_run_id"} & provenance_fields:
        violations.append(Violation(PYTHON_ROOT / "core" / "models" / "provenance.py", "snapshot provenance must not restore action-specific latest-run fields"))
    projection_root = PYTHON_ROOT / "core" / "projections"
    fleet_model_path = PYTHON_ROOT / "core" / "models" / "fleet.py"
    repository_model_path = PYTHON_ROOT / "core" / "models" / "repository.py"
    fleet_service_path = PYTHON_ROOT / "services" / "fleet.py"

    projection_text = "\n".join(path.read_text(encoding="utf-8") for path in projection_root.glob("*.py"))
    for token in (
        "def readiness_from_init(",
        "def build_operation_state(",
        "def build_fleet_repository(",
        "def build_fleet_summary(",
        "def snapshot_operation_sources(",
        "def build_fleet_snapshot(",
        "def explain_repository_guidance(",
        "state_revision",
        "journal_revision",
        "latest_fleet_runs",
    ):
        if token not in projection_text:
            violations.append(Violation(projection_root, f"canonical read-model projection missing {token!r}"))

    model_text = fleet_model_path.read_text(encoding="utf-8")
    for token in (
        "validate_explanation_projection",
        "validate_operation_projection_lineage",
        "validate_current_projection",
        "validate_repository_membership",
        "validate_run_references",
        "validate_generation_time_lineage",
        "validate_derived_read_model",
        "latest_fleet_runs: list[FleetRunDetail]",
    ):
        if token not in model_text:
            violations.append(Violation(fleet_model_path, f"snapshot derivation guard missing {token!r}"))

    repository_text = repository_model_path.read_text(encoding="utf-8")
    if "self.repository_id != expected" not in repository_text:
        violations.append(
            Violation(repository_model_path, "repository identity must reject explicit IDs that drift from canonical path")
        )

    fleet_text = fleet_service_path.read_text(encoding="utf-8")
    if "return build_fleet_snapshot(" not in fleet_text:
        violations.append(Violation(fleet_service_path, "FleetService must publish snapshots through the canonical builder"))
    if "return FleetSnapshot(" in fleet_text:
        violations.append(Violation(fleet_service_path, "FleetService must not independently assemble FleetSnapshot"))
    if "state = self._state.read_view()" not in fleet_text or "journal = state.journal" not in fleet_text or "state_revision=state.state_revision" not in fleet_text:
        violations.append(Violation(fleet_service_path, "FleetService snapshot must capture exactly one durable local-state read view"))
    if "journal.current(" not in fleet_text:
        violations.append(Violation(fleet_service_path, "repository operation state must derive from the pinned journal read view"))
    if "self._journal.current(" in fleet_text or "self._journal.read_view(" in fleet_text:
        violations.append(Violation(fleet_service_path, "snapshot projections must not bypass the pinned journal read view"))
    return violations
