from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from uv_fleet.core.models.attention import FleetAttention
from uv_fleet.core.vocabulary import FleetScope, OperationAction, ReadinessState, ResultFreshness
from uv_fleet.core.models.explanation import RepositoryExplanation
from uv_fleet.core.models.operation import OperationReport
from uv_fleet.core.models.provenance import FleetSnapshotProvenance
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.models.review import ReviewPreparation
from uv_fleet.core.models.run import FleetRunDetail


class OperationState(BaseModel):
    report: OperationReport
    freshness: ResultFreshness
    explanation: RepositoryExplanation




class FleetRepository(BaseModel):
    repository: RepositoryIdentity
    scope: FleetScope
    exclusion_reason: str | None = None
    excluded_at: AwareDatetime | None = None
    readiness_state: ReadinessState
    guidance: RepositoryExplanation
    init: OperationState | None = None
    plan: OperationState | None = None
    update: OperationState | None = None
    verify: OperationState | None = None

    @model_validator(mode="after")
    def validate_operation_projection_lineage(self) -> "FleetRepository":
        states = self.operation_states()
        for action, state in states:
            if state is None:
                continue
            if state.report.action is not action:
                raise ValueError(f"FleetRepository {action.value} slot requires a {action.value} report")
            if state.report.repository.repository_id != self.repository.repository_id:
                raise ValueError("FleetRepository operation states must match repository identity")
        return self

    @model_validator(mode="after")
    def validate_scope_shape(self) -> "FleetRepository":
        states = tuple(state for _, state in self.operation_states())
        if self.scope is FleetScope.EXCLUDED:
            if any(state is not None for state in states):
                raise ValueError("Excluded FleetRepository entries must not carry operation state")
            if self.exclusion_reason is None or self.excluded_at is None:
                raise ValueError("Excluded FleetRepository entries require exclusion metadata")
        elif self.exclusion_reason is not None or self.excluded_at is not None:
            raise ValueError("Included FleetRepository entries cannot carry exclusion metadata")
        return self


    def operation_states(self) -> tuple[tuple[OperationAction, OperationState | None], ...]:
        return (
            (OperationAction.INIT, self.init),
            (OperationAction.PLAN, self.plan),
            (OperationAction.UPDATE, self.update),
            (OperationAction.VERIFY, self.verify),
        )


class FleetSummary(BaseModel):
    discovered: int = 0
    included: int = 0
    excluded: int = 0
    not_checked: int = 0
    ready_for_update: int = 0
    stale: int = 0
    needs_attention: int = 0
    updated: int = 0
    unchanged: int = 0
    failed: int = 0


class FleetSnapshot(BaseModel):
    provenance: FleetSnapshotProvenance
    summary: FleetSummary
    attention: FleetAttention
    review_preparation: ReviewPreparation | None = None
    repositories: list[FleetRepository] = Field(default_factory=list)
    active_fleet_run: FleetRunDetail | None = None
    latest_fleet_runs: list[FleetRunDetail] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_repository_membership(self) -> "FleetSnapshot":
        repository_ids = [repository.repository.repository_id for repository in self.repositories]
        if len(repository_ids) != len(set(repository_ids)):
            raise ValueError("FleetSnapshot repositories must contain unique repository identities")
        operation_ids = [source.operation_id for source in self.provenance.source_operations]
        if len(operation_ids) != len(set(operation_ids)):
            raise ValueError("FleetSnapshot source operation IDs must be unique")
        return self

    @model_validator(mode="after")
    def validate_run_references(self) -> "FleetSnapshot":
        actions = [detail.run.action for detail in self.latest_fleet_runs]
        if len(actions) != len(set(actions)):
            raise ValueError("FleetSnapshot latest_fleet_runs must contain at most one run per action")
        return self


    @model_validator(mode="after")
    def validate_generation_time_lineage(self) -> "FleetSnapshot":
        source_times = [
            state.report.provenance.finished_at
            for repository in self.repositories
            for _, state in repository.operation_states()
            if state is not None
        ]
        details = self._run_details()
        run_times = [
            timestamp
            for detail in details
            for timestamp in (detail.run.accepted_at, detail.run.started_at, detail.run.finished_at)
            if timestamp is not None
        ]
        operation_times = [
            report.provenance.finished_at for detail in details for report in detail.operations
        ]
        if any(
            timestamp > self.provenance.generated_at
            for timestamp in (*source_times, *run_times, *operation_times)
        ):
            raise ValueError("FleetSnapshot generated_at cannot precede its source facts")
        return self



    def latest_run(self, action: OperationAction) -> FleetRunDetail | None:
        return next(
            (detail for detail in self.latest_fleet_runs if detail.run.action is action),
            None,
        )

    def _run_details(self) -> list[FleetRunDetail]:
        details = list(self.latest_fleet_runs)
        if self.active_fleet_run is not None and all(
            detail.run.fleet_run_id != self.active_fleet_run.run.fleet_run_id
            for detail in details
        ):
            details.append(self.active_fleet_run)
        return details
