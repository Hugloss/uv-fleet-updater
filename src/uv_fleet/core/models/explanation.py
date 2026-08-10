from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from uv_fleet.core.models.enums import (
    AuditState,
    CheckState,
    GitBranchState,
    OperationDiagnosticCode,
    RemoteState,
    RiskLevel,
    ValidationState,
)


class StrictExplanationModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OperationPhase(StrEnum):
    SCOPE = "SCOPE"
    TOOLING = "TOOLING"
    GIT = "GIT"
    BASELINE = "BASELINE"
    RESOLUTION = "RESOLUTION"
    SYNC = "SYNC"
    SECURITY = "SECURITY"
    TESTS = "TESTS"
    FINAL_VALIDATION = "FINAL_VALIDATION"
    READY = "READY"


class ReasonCode(StrEnum):
    EXCLUDED = "EXCLUDED"
    NOT_CHECKED = "NOT_CHECKED"
    READY = "READY"
    READINESS_STALE = "READINESS_STALE"
    DIRTY_WORKTREE = "DIRTY_WORKTREE"
    UV_LOCK_MISSING = "UV_LOCK_MISSING"
    TOOLING_REQUIRED = "TOOLING_REQUIRED"
    REMOTE_AHEAD = "REMOTE_AHEAD"
    REMOTE_DIVERGED = "REMOTE_DIVERGED"
    REMOTE_UNAVAILABLE = "REMOTE_UNAVAILABLE"
    DEPENDENCIES_UPDATED = "DEPENDENCIES_UPDATED"
    NO_UPDATES = "NO_UPDATES"
    TESTS_FAILED = "TESTS_FAILED"
    VULNERABILITIES_FOUND = "VULNERABILITIES_FOUND"
    AUDIT_UNAVAILABLE = "AUDIT_UNAVAILABLE"
    LOCK_DRIFT = "LOCK_DRIFT"
    UNEXPECTED_FILE_CHANGES = "UNEXPECTED_FILE_CHANGES"
    GIT_POSITION_CHANGED = "GIT_POSITION_CHANGED"
    VERIFICATION_FAILED = "VERIFICATION_FAILED"
    ENGINE_CONTRACT_INVALID = "ENGINE_CONTRACT_INVALID"
    ENGINE_REPORT_MISSING = "ENGINE_REPORT_MISSING"
    OPERATION_FAILED = "OPERATION_FAILED"
    MANUAL_ACTION_REQUIRED = "MANUAL_ACTION_REQUIRED"
    REVIEW_PREPARED = "REVIEW_PREPARED"
    MIGRATION_APPLIED = "MIGRATION_APPLIED"

    @property
    def phase(self) -> OperationPhase:
        return reason_semantics(self).phase

    @property
    def risk(self) -> RiskLevel:
        return reason_semantics(self).risk

    @property
    def auto_fix_action(self) -> AutoFixAction | None:
        return reason_semantics(self).auto_fix_action

    @property
    def can_auto_fix(self) -> bool:
        return self.auto_fix_action is not None


class AutoFixAction(StrEnum):
    INITIALIZE = "INITIALIZE"
    GIT_PREPARE = "GIT_PREPARE"


@dataclass(frozen=True, slots=True)
class ReasonSemantics:
    phase: OperationPhase
    risk: RiskLevel
    auto_fix_action: AutoFixAction | None = None


_REASON_SEMANTICS: dict[ReasonCode, ReasonSemantics] = {
    ReasonCode.EXCLUDED: ReasonSemantics(OperationPhase.SCOPE, RiskLevel.NONE),
    ReasonCode.NOT_CHECKED: ReasonSemantics(
        OperationPhase.READY,
        RiskLevel.NONE,
        AutoFixAction.INITIALIZE,
    ),
    ReasonCode.READY: ReasonSemantics(OperationPhase.READY, RiskLevel.NONE),
    ReasonCode.READINESS_STALE: ReasonSemantics(
        OperationPhase.READY,
        RiskLevel.LOW,
        AutoFixAction.INITIALIZE,
    ),
    ReasonCode.DIRTY_WORKTREE: ReasonSemantics(OperationPhase.GIT, RiskLevel.MEDIUM),
    ReasonCode.UV_LOCK_MISSING: ReasonSemantics(OperationPhase.BASELINE, RiskLevel.MEDIUM),
    ReasonCode.TOOLING_REQUIRED: ReasonSemantics(OperationPhase.TOOLING, RiskLevel.MEDIUM),
    ReasonCode.REMOTE_AHEAD: ReasonSemantics(OperationPhase.GIT, RiskLevel.MEDIUM),
    ReasonCode.REMOTE_DIVERGED: ReasonSemantics(OperationPhase.GIT, RiskLevel.HIGH),
    ReasonCode.REMOTE_UNAVAILABLE: ReasonSemantics(OperationPhase.GIT, RiskLevel.MEDIUM),
    ReasonCode.DEPENDENCIES_UPDATED: ReasonSemantics(
        OperationPhase.FINAL_VALIDATION,
        RiskLevel.LOW,
    ),
    ReasonCode.NO_UPDATES: ReasonSemantics(OperationPhase.FINAL_VALIDATION, RiskLevel.NONE),
    ReasonCode.TESTS_FAILED: ReasonSemantics(OperationPhase.TESTS, RiskLevel.MEDIUM),
    ReasonCode.VULNERABILITIES_FOUND: ReasonSemantics(OperationPhase.SECURITY, RiskLevel.HIGH),
    ReasonCode.AUDIT_UNAVAILABLE: ReasonSemantics(OperationPhase.SECURITY, RiskLevel.MEDIUM),
    ReasonCode.LOCK_DRIFT: ReasonSemantics(OperationPhase.FINAL_VALIDATION, RiskLevel.HIGH),
    ReasonCode.UNEXPECTED_FILE_CHANGES: ReasonSemantics(
        OperationPhase.FINAL_VALIDATION,
        RiskLevel.HIGH,
    ),
    ReasonCode.GIT_POSITION_CHANGED: ReasonSemantics(OperationPhase.GIT, RiskLevel.HIGH),
    ReasonCode.VERIFICATION_FAILED: ReasonSemantics(
        OperationPhase.FINAL_VALIDATION,
        RiskLevel.HIGH,
    ),
    ReasonCode.ENGINE_CONTRACT_INVALID: ReasonSemantics(
        OperationPhase.FINAL_VALIDATION,
        RiskLevel.HIGH,
    ),
    ReasonCode.ENGINE_REPORT_MISSING: ReasonSemantics(
        OperationPhase.FINAL_VALIDATION,
        RiskLevel.HIGH,
    ),
    ReasonCode.OPERATION_FAILED: ReasonSemantics(OperationPhase.FINAL_VALIDATION, RiskLevel.HIGH),
    ReasonCode.MANUAL_ACTION_REQUIRED: ReasonSemantics(OperationPhase.BASELINE, RiskLevel.MEDIUM),
    ReasonCode.REVIEW_PREPARED: ReasonSemantics(OperationPhase.FINAL_VALIDATION, RiskLevel.NONE),
    ReasonCode.MIGRATION_APPLIED: ReasonSemantics(OperationPhase.FINAL_VALIDATION, RiskLevel.LOW),
}


def reason_semantics(reason_code: ReasonCode) -> ReasonSemantics:
    """Return the one canonical semantic interpretation of a machine reason code."""
    return _REASON_SEMANTICS[reason_code]


class SystemActionCode(StrEnum):
    CHECKED_PROJECT = "CHECKED_PROJECT"
    CHECKED_TOOLS = "CHECKED_TOOLS"
    CHECKED_GIT = "CHECKED_GIT"
    PREPARED_GIT = "PREPARED_GIT"
    RESOLVED_DEPENDENCIES = "RESOLVED_DEPENDENCIES"
    SYNCED_ENVIRONMENT = "SYNCED_ENVIRONMENT"
    VALIDATED_LOCK = "VALIDATED_LOCK"
    VALIDATED_ENVIRONMENT = "VALIDATED_ENVIRONMENT"
    RAN_SECURITY_AUDIT = "RAN_SECURITY_AUDIT"
    RAN_TESTS = "RAN_TESTS"
    CHECKED_INVARIANTS = "CHECKED_INVARIANTS"


class GitEvidence(StrictExplanationModel):
    branch_state: GitBranchState = GitBranchState.NOT_CHECKED
    branch: str | None = None
    default_branch: str | None = None
    remote_state: RemoteState = RemoteState.NOT_CHECKED
    unexpected_files: list[str] = Field(default_factory=list)


class DependencyEvidence(StrictExplanationModel):
    packages_changed: int = 0
    direct_changed: int = 0
    transitive_changed: int = 0


class ValidationEvidence(StrictExplanationModel):
    environment_sync: CheckState = CheckState.NOT_RUN
    lockfile: ValidationState = ValidationState.NOT_RUN
    environment: ValidationState = ValidationState.NOT_RUN
    security_audit: AuditState = AuditState.NOT_RUN
    tests: CheckState = CheckState.NOT_RUN


class DiagnosticEvidence(StrictExplanationModel):
    code: OperationDiagnosticCode
    detail: str


class ExplanationEvidence(StrictExplanationModel):
    exclusion_reason: str | None = None
    git: GitEvidence | None = None
    dependencies: DependencyEvidence | None = None
    validation: ValidationEvidence | None = None
    diagnostic: DiagnosticEvidence | None = None


class RepositoryExplanation(StrictExplanationModel):
    phase: OperationPhase
    reason_code: ReasonCode
    risk: RiskLevel = RiskLevel.NONE
    can_auto_fix: bool = False
    auto_fix_action: AutoFixAction | None = None
    evidence: ExplanationEvidence = Field(default_factory=ExplanationEvidence)
    system_actions: list[SystemActionCode] = Field(default_factory=list)
