from __future__ import annotations

from uv_fleet.core.capabilities import fleet_supported_actions

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from uv_fleet.core.identity import stable_id
from uv_fleet.core.models.attention import FleetAttention
from uv_fleet.core.models.enums import FleetScope, OperationAction, ReadinessState, ResultFreshness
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

    @model_validator(mode="after")
    def validate_explanation_projection(self) -> "OperationState":
        from uv_fleet.core.projections import explain_operation

        if self.explanation != explain_operation(self.report):
            raise ValueError("OperationState explanation must be derived from its OperationReport")
        return self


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
    def validate_current_projection(self) -> "FleetRepository":
        from uv_fleet.core.projections import explain_repository_guidance, readiness_from_init

        states = tuple(state for _, state in self.operation_states())
        if self.scope is FleetScope.EXCLUDED:
            if any(state is not None for state in states):
                raise ValueError("Excluded FleetRepository entries must not carry operation state")
            if self.readiness_state is not ReadinessState.NOT_CHECKED:
                raise ValueError("Excluded FleetRepository readiness must be NOT_CHECKED")
        else:
            if self.exclusion_reason is not None or self.excluded_at is not None:
                raise ValueError("Included FleetRepository entries cannot carry exclusion metadata")
            expected = readiness_from_init(
                self.init.report if self.init else None,
                self.init.freshness if self.init else None,
            )
            if self.readiness_state is not expected:
                raise ValueError("FleetRepository readiness must be derived from its Init result")
        expected_guidance = explain_repository_guidance(
            self.scope,
            self.readiness_state,
            self.init,
            self.plan,
            self.update,
            self.verify,
            self.exclusion_reason,
        )
        if self.guidance != expected_guidance:
            raise ValueError("FleetRepository guidance must be derived from canonical current state")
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
        if any(action not in fleet_supported_actions() for action in actions):
            raise ValueError("FleetSnapshot latest_fleet_runs may contain only fleet-supported actions")
        expected_ids = {
            detail.run.action: detail.run.fleet_run_id for detail in self.latest_fleet_runs
        }
        if self.provenance.latest_fleet_run_ids != expected_ids:
            raise ValueError("FleetSnapshot provenance latest run IDs must match embedded runs")
        active_id = self.active_fleet_run.run.fleet_run_id if self.active_fleet_run else None
        if self.provenance.active_fleet_run_id != active_id:
            raise ValueError("FleetSnapshot provenance active run ID must match embedded run")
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

    @model_validator(mode="after")
    def validate_derived_read_model(self) -> "FleetSnapshot":
        from uv_fleet.core.projections import (
            build_fleet_attention,
            build_fleet_summary,
            build_review_preparation,
            snapshot_operation_sources,
            snapshot_payload,
        )

        expected_summary = build_fleet_summary(self.repositories, self.latest_fleet_runs)
        expected_review = build_review_preparation(self.repositories, self.latest_fleet_runs)
        if self.review_preparation != expected_review:
            raise ValueError("FleetSnapshot review_preparation must be derived from canonical run facts")
        expected_attention = build_fleet_attention(self.repositories)
        if self.attention != expected_attention:
            raise ValueError("FleetSnapshot attention must be derived from canonical repository state")
        if self.summary != expected_summary:
            raise ValueError("FleetSnapshot summary must be derived from canonical repository/run state")
        expected_sources = snapshot_operation_sources(
            self.repositories,
            self.active_fleet_run,
            self.latest_fleet_runs,
        )
        if self.provenance.source_operations != expected_sources:
            raise ValueError("FleetSnapshot source_operations must match embedded operation facts")
        expected_policy_ids = sorted(
            {source.policy_id for source in expected_sources if source.policy_id is not None}
        )
        if self.provenance.policy_ids != expected_policy_ids:
            raise ValueError("FleetSnapshot policy_ids must match source operation policies")
        payload = snapshot_payload(
            self.summary,
            self.attention,
            self.review_preparation,
            self.repositories,
            self.provenance.state_revision,
            self.provenance.journal_revision,
            self.active_fleet_run,
            self.latest_fleet_runs,
        )
        if self.provenance.snapshot_id != stable_id("snapshot", payload):
            raise ValueError("Fleet snapshot_id does not match its canonical source content")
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
