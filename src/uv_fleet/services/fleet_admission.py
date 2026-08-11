from __future__ import annotations

from dataclasses import dataclass

from uv_fleet.core.capability_model import ResolvedCapabilityIntent
from uv_fleet.core.errors import ExecutionBusy
from uv_fleet.core.models.repository import RepositoryCatalogEntry
from uv_fleet.runtime.state import LocalState
from uv_fleet.services.fleet import FleetService
from uv_fleet.services.invariant_auditor import SystemInvariantAuditor
from uv_fleet.services.runtime_safety import RuntimeSafetyService


@dataclass(frozen=True, slots=True)
class FleetAdmissionPlan:
    """Targets and safety epoch derived from one durable admission observation."""

    durable_revision: int
    targets: tuple[RepositoryCatalogEntry, ...]


class FleetAdmissionPlanner:
    """Build one Fleet admission plan from a single durable SQLite observation.

    Durable scope/Journal facts and runtime-safety evidence are read in one transaction.
    Repository discovery may happen after that transaction closes; the existing
    repository effect fence protects filesystem drift and the execution CAS protects
    any durable-state drift before admission commits.
    """

    def __init__(
        self,
        state: LocalState,
        fleet: FleetService,
        auditor: SystemInvariantAuditor,
        runtime_safety: RuntimeSafetyService,
    ) -> None:
        self._state = state
        self._fleet = fleet
        self._auditor = auditor
        self._runtime_safety = runtime_safety

    def plan(
        self,
        intent: ResolvedCapabilityIntent,
        *,
        repository_ids: set[str] | None = None,
    ) -> FleetAdmissionPlan:
        with self._state.database.transaction() as connection:
            cut = self._auditor.read_cut_in(connection)
            state = (
                None
                if cut.journal is None
                else self._state.read_view_in(connection, journal=cut.journal)
            )

        proof = self._runtime_safety.admit_cut(cut)
        if cut.active_lease is not None:
            owner = (
                f"Fleet execution {cut.active_lease.fleet_run_id}"
                if cut.active_lease.kind == "FLEET"
                else "Direct execution"
            )
            raise ExecutionBusy(f"{owner} is already active")
        assert proof.durable_revision is not None
        assert state is not None
        if state.durable_revision != proof.durable_revision:
            raise AssertionError("Fleet admission cut produced mismatched durable revisions")

        targets = self._fleet.target_selection(
            intent,
            state=state,
            repository_ids=repository_ids,
        )
        return FleetAdmissionPlan(
            durable_revision=proof.durable_revision,
            targets=targets,
        )
