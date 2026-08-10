from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from uv_fleet.core.models.enums import (
    AuditState,
    CheckState,
    DeferredCheck,
    DependencyChangeKind,
    DependencyKind,
    ExecutionStatus,
    FileState,
    FleetScope,
    GitBranchState,
    GitFinalState,
    InvariantState,
    LockDriftState,
    LockPresenceState,
    OperationAction,
    OperationDiagnosticCode,
    PythonPinReadiness,
    ReadinessCheckState,
    RemoteState,
    ResolutionState,
    SafeGitPreparationState,
    SnapshotState,
    SummaryKind,
    UvCompatibilityState,
    ValidationState,
    Verdict,
    WorktreeState,
)
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.policy import PolicySnapshot
from uv_fleet.core.models.provenance import OperationProvenance
from uv_fleet.core.models.migration import MigrationResult
from uv_fleet.core.models.recipe import UvRecipeResult
from uv_fleet.core.models.repository import RepositoryIdentity
from uv_fleet.core.capabilities import validate_operation_intent
from uv_fleet.core.models.target import OperationTarget
from uv_fleet.core.policy import OPERATION_SCHEMA_VERSION


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OperationDiagnostic(StrictModel):
    code: OperationDiagnosticCode
    detail: str


class ReadinessChecks(StrictModel):
    project: ReadinessCheckState = ReadinessCheckState.NOT_CHECKED
    tools: ReadinessCheckState = ReadinessCheckState.NOT_CHECKED
    working_tree: WorktreeState = WorktreeState.NOT_CHECKED
    branch_state: GitBranchState = GitBranchState.NOT_CHECKED
    branch: str | None = None
    default_branch: str | None = None
    remote_name: str | None = None
    remote_state: RemoteState = RemoteState.NOT_CHECKED
    uv_lock: LockPresenceState = LockPresenceState.NOT_CHECKED
    python_pin: PythonPinReadiness = PythonPinReadiness.NOT_CHECKED
    safe_git_preparation: SafeGitPreparationState = SafeGitPreparationState.NONE


class ToolchainResult(StrictModel):
    uv_fleet_updater: str | None = None
    uv: str | None = None
    uv_status: UvCompatibilityState = UvCompatibilityState.NOT_CHECKED
    git: str | None = None
    python: str | None = None


class PythonRuntimeResult(StrictModel):
    requires: str | None = None
    pin: str | None = None
    selected: str | None = None



class GitResult(StrictModel):
    branch_state: GitBranchState = GitBranchState.NOT_CHECKED
    branch: str | None = None
    initial_state: WorktreeState = WorktreeState.UNKNOWN
    remote_name: str | None = None
    default_branch: str | None = None
    remote_state: RemoteState = RemoteState.NOT_CHECKED
    final_state: GitFinalState = GitFinalState.UNKNOWN
    head_before: str | None = None
    head_after: str | None = None
    head_invariant: InvariantState = InvariantState.NOT_RUN
    worktree_invariant: InvariantState = InvariantState.NOT_RUN
    unexpected_files: list[str] = Field(default_factory=list)


class DependencyChange(StrictModel):
    name: str
    dependency_kind: DependencyKind
    before: str | None
    after: str | None
    changes: list[DependencyChangeKind]


class DependencyResult(StrictModel):
    resolution: ResolutionState = ResolutionState.NOT_RUN
    pyproject_toml: FileState = FileState.UNCHANGED
    uv_lock: FileState = FileState.MISSING
    lock_drift: LockDriftState = LockDriftState.NOT_RUN
    standard_snapshot: SnapshotState = SnapshotState.NOT_RUN
    direct_dependency_count: int = 0
    packages_changed: int = 0
    direct_changed: int = 0
    transitive_changed: int = 0
    added: int = 0
    removed: int = 0
    version_changes: int = 0
    source_changes: int = 0
    artifact_changes: int = 0
    artifact_only_changes: int = 0
    changes: list[DependencyChange] = Field(default_factory=list)


class ValidationResult(StrictModel):
    environment_sync: CheckState = CheckState.NOT_RUN
    lockfile: ValidationState = ValidationState.NOT_RUN
    environment: ValidationState = ValidationState.NOT_RUN
    security_audit: AuditState = AuditState.NOT_RUN
    tests: CheckState = CheckState.NOT_RUN


class OperationReport(StrictModel):
    """Canonical machine result shared by engine, API, CLI, mani reports, and UX."""

    schema_version: int = OPERATION_SCHEMA_VERSION
    summary_kind: SummaryKind = SummaryKind.OPERATION
    provenance: OperationProvenance
    action: OperationAction
    target: OperationTarget | None = None
    repository: RepositoryIdentity
    execution_status: ExecutionStatus = ExecutionStatus.NOT_RUN
    repository_verdict: Verdict = Verdict.UNKNOWN
    reason_code: ReasonCode
    scope: FleetScope = FleetScope.INCLUDED
    excluded: bool = False
    exclusion_reason: str | None = None
    readiness: ReadinessChecks | None = None
    tools: ToolchainResult | None = None
    python: PythonRuntimeResult | None = None
    policy: PolicySnapshot | None = None
    git: GitResult | None = None
    dependencies: DependencyResult | None = None
    validation: ValidationResult | None = None
    diagnostic: OperationDiagnostic | None = None
    recipe: UvRecipeResult | None = None
    migration: MigrationResult | None = None
    deferred_to_update: list[DeferredCheck] = Field(default_factory=list)

    @field_validator("schema_version")
    @classmethod
    def validate_schema_version(cls, value: int) -> int:
        if value != OPERATION_SCHEMA_VERSION:
            raise ValueError(
                f"Unsupported operation schema version {value}; expected {OPERATION_SCHEMA_VERSION}"
            )
        return value

    @model_validator(mode="after")
    def validate_target_action(self) -> "OperationReport":
        validate_operation_intent(self.action, self.target)
        if self.recipe is not None and self.action is not OperationAction.RECIPE:
            raise ValueError("Recipe results belong only to recipe operations")
        if self.action is OperationAction.RECIPE and self.recipe is None:
            raise ValueError("Recipe operations require a structured recipe result")
        if self.migration is not None and self.action is not OperationAction.ADOPT_UV:
            raise ValueError("Migration results belong only to adopt-uv operations")
        if self.action is OperationAction.ADOPT_UV and self.migration is None:
            raise ValueError("Adopt-UV operations require a structured migration result")
        return self

    @model_validator(mode="after")
    def validate_provenance_identity(self) -> "OperationReport":
        if self.provenance.repository_id != self.repository.repository_id:
            raise ValueError("Operation provenance repository_id must match repository identity")
        if self.policy is None:
            if self.provenance.policy_id is not None:
                raise ValueError("Operation provenance policy_id requires a policy snapshot")
            return self
        if self.provenance.policy_id != self.policy.policy_id:
            raise ValueError("Operation provenance policy_id must match the policy snapshot")
        if not (self.provenance.started_at <= self.policy.captured_at <= self.provenance.finished_at):
            raise ValueError("Policy snapshot must be captured within the operation interval")
        return self


class OperationExecution(BaseModel):
    returncode: int
    stdout: str
    stderr: str
    report: OperationReport
