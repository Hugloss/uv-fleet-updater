from __future__ import annotations

from dataclasses import dataclass

from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import ValidationResult
from uv_fleet.core.models.policy import PolicySnapshot
from uv_fleet.core.vocabulary import (
    AuditState,
    CheckState,
    InvariantState,
    ResolutionState,
    ValidationState,
    Verdict,
)


@dataclass(frozen=True, slots=True)
class UpdateEvidence:
    """Side-effect-free evidence used to classify one dependency update attempt."""

    command_returncode: int
    changed: bool
    validation: ValidationResult | None
    validation_attempted: bool
    policy: PolicySnapshot
    head_invariant: InvariantState
    worktree_invariant: InvariantState


@dataclass(frozen=True, slots=True)
class UpdateOutcome:
    reason: ReasonCode
    verdict: Verdict
    returncode: int
    resolution: ResolutionState


def classify_update_outcome(evidence: UpdateEvidence) -> UpdateOutcome:
    """Apply one explicit precedence order to update execution evidence.

    Repository integrity outranks command/validation results because a successful
    dependency resolution is not authoritative if Git position or allowed-file
    invariants were violated.  Validation outcomes then outrank ordinary
    UPDATED/NO_UPDATES success.
    """
    base_resolution = _resolution(evidence)
    if evidence.head_invariant is InvariantState.FAILED:
        return UpdateOutcome(ReasonCode.GIT_POSITION_CHANGED, Verdict.FAILED, 1, base_resolution)
    if evidence.worktree_invariant is InvariantState.FAILED:
        return UpdateOutcome(ReasonCode.UNEXPECTED_FILE_CHANGES, Verdict.FAILED, 1, base_resolution)
    if evidence.command_returncode != 0:
        return UpdateOutcome(
            ReasonCode.OPERATION_FAILED,
            Verdict.FAILED,
            evidence.command_returncode,
            ResolutionState.FAILED,
        )
    if evidence.validation is not None:
        validation = evidence.validation
        if validation.tests is CheckState.FAILED:
            return UpdateOutcome(ReasonCode.TESTS_FAILED, Verdict.FAILED, 1, base_resolution)
        if (
            validation.security_audit is AuditState.VULNERABILITIES_FOUND
            and evidence.policy.values.fail_on_audit
        ):
            return UpdateOutcome(ReasonCode.VULNERABILITIES_FOUND, Verdict.FAILED, 1, base_resolution)
        if (
            validation.security_audit is AuditState.UNAVAILABLE
            and evidence.policy.values.require_audit
        ):
            return UpdateOutcome(ReasonCode.AUDIT_UNAVAILABLE, Verdict.FAILED, 1, base_resolution)
        if (
            validation.environment_sync is CheckState.FAILED
            or validation.lockfile is ValidationState.INVALID
            or validation.environment is ValidationState.INVALID
        ):
            return UpdateOutcome(ReasonCode.VERIFICATION_FAILED, Verdict.FAILED, 1, base_resolution)
    if evidence.changed:
        return UpdateOutcome(ReasonCode.DEPENDENCIES_UPDATED, Verdict.UPDATED, 0, ResolutionState.UPDATED)
    return UpdateOutcome(ReasonCode.NO_UPDATES, Verdict.UNCHANGED, 0, ResolutionState.NO_UPDATES)


def _resolution(evidence: UpdateEvidence) -> ResolutionState:
    if evidence.command_returncode != 0 or not evidence.validation_attempted:
        return ResolutionState.FAILED
    return ResolutionState.UPDATED if evidence.changed else ResolutionState.NO_UPDATES
