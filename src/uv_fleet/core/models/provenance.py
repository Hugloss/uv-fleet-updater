from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from uv_fleet.core.identity import new_operation_id, stable_id
from uv_fleet.core.vocabulary import (
    GitBranchState,
    OperationAction,
    WorktreeState,
)
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.time import utc_now


class StrictProvenanceModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RepositoryStateFingerprint(StrictProvenanceModel):
    state_id: str
    captured_at: AwareDatetime
    head_sha: str | None = None
    branch_state: GitBranchState
    branch: str | None = None
    worktree_state: WorktreeState
    pyproject_sha256: str | None = None
    uv_lock_sha256: str | None = None

    @model_validator(mode="after")
    def validate_state_id(self) -> "RepositoryStateFingerprint":
        payload = {
            "head_sha": self.head_sha,
            "branch_state": self.branch_state.value,
            "branch": self.branch,
            "worktree_state": self.worktree_state.value,
            "pyproject_sha256": self.pyproject_sha256,
            "uv_lock_sha256": self.uv_lock_sha256,
        }
        expected = stable_id("state", payload)
        if self.state_id != expected:
            raise ValueError("Repository fingerprint state_id does not match its canonical content")
        return self


class OperationProvenance(StrictProvenanceModel):
    operation_id: str
    fleet_run_id: str | None = None
    started_at: AwareDatetime
    finished_at: AwareDatetime
    repository_id: str
    policy_id: str | None = None
    before: RepositoryStateFingerprint | None = None
    after: RepositoryStateFingerprint | None = None

    @model_validator(mode="after")
    def validate_time_order(self) -> "OperationProvenance":
        if self.finished_at < self.started_at:
            raise ValueError("Operation finished_at cannot be before started_at")
        states = [state for state in (self.before, self.after) if state is not None]
        if any(state.captured_at < self.started_at or state.captured_at > self.finished_at for state in states):
            raise ValueError("Repository fingerprints must be captured within the operation interval")
        if self.before is not None and self.after is not None:
            if self.after.captured_at < self.before.captured_at:
                raise ValueError("Operation after fingerprint cannot precede before fingerprint")
        return self


class SnapshotOperationSource(StrictProvenanceModel):
    repository_id: str
    action: OperationAction
    operation_id: str
    fleet_run_id: str | None = None
    policy_id: str | None = None


class FleetSnapshotProvenance(StrictProvenanceModel):
    snapshot_id: str
    generated_at: AwareDatetime
    durable_revision: int = Field(ge=0)
    journal_revision: int = Field(ge=0)
    source_operations: list[SnapshotOperationSource] = Field(default_factory=list)
    active_fleet_run_id: str | None = None
    latest_fleet_run_ids: dict[OperationAction, str] = Field(default_factory=dict)
    policy_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_revision_lineage(self) -> "FleetSnapshotProvenance":
        if self.journal_revision > self.durable_revision:
            raise ValueError("Snapshot journal revision cannot exceed durable state revision")
        return self


def create_operation_provenance(
    repository: RepositoryIdentity,
    *,
    fleet_run_id: str | None = None,
    operation_id: str | None = None,
) -> OperationProvenance:
    now = utc_now()
    return OperationProvenance(
        operation_id=operation_id or new_operation_id(),
        fleet_run_id=fleet_run_id,
        started_at=now,
        finished_at=now,
        repository_id=repository.repository_id,
        policy_id=None,
        before=None,
        after=None,
    )
