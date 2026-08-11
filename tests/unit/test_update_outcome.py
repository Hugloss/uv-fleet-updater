from __future__ import annotations

import pytest

from tests.factories.policy import make_policy_snapshot
from uv_fleet.core.models.explanation import ReasonCode
from uv_fleet.core.models.operation import ValidationResult
from uv_fleet.core.vocabulary import (
    AuditState,
    CheckState,
    InvariantState,
    ResolutionState,
    ValidationState,
    Verdict,
)
from uv_fleet.engine.operations.update_outcome import UpdateEvidence, classify_update_outcome


def evidence(**overrides: object) -> UpdateEvidence:
    values: dict[str, object] = {
        "command_returncode": 0,
        "changed": True,
        "validation": ValidationResult(),
        "validation_attempted": True,
        "policy": make_policy_snapshot(),
        "head_invariant": InvariantState.PASSED,
        "worktree_invariant": InvariantState.PASSED,
    }
    values.update(overrides)
    return UpdateEvidence(**values)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("override", "reason"),
    [
        ({"validation": ValidationResult(tests=CheckState.FAILED)}, ReasonCode.TESTS_FAILED),
        (
            {"validation": ValidationResult(security_audit=AuditState.VULNERABILITIES_FOUND)},
            ReasonCode.VULNERABILITIES_FOUND,
        ),
        (
            {"validation": ValidationResult(environment_sync=CheckState.FAILED)},
            ReasonCode.VERIFICATION_FAILED,
        ),
        (
            {"validation": ValidationResult(lockfile=ValidationState.INVALID)},
            ReasonCode.VERIFICATION_FAILED,
        ),
        (
            {"validation": ValidationResult(environment=ValidationState.INVALID)},
            ReasonCode.VERIFICATION_FAILED,
        ),
    ],
)
def test_validation_failures_have_explicit_precedence(
    override: dict[str, object], reason: ReasonCode
) -> None:
    outcome = classify_update_outcome(evidence(**override))
    assert outcome.reason is reason
    assert outcome.verdict is Verdict.FAILED
    assert outcome.returncode == 1
    assert outcome.resolution is ResolutionState.UPDATED


def test_required_unavailable_audit_is_failure() -> None:
    policy = make_policy_snapshot()
    policy = policy.model_copy(
        update={"values": policy.values.model_copy(update={"require_audit": True})}
    )
    outcome = classify_update_outcome(
        evidence(
            policy=policy,
            validation=ValidationResult(security_audit=AuditState.UNAVAILABLE),
        )
    )
    assert outcome.reason is ReasonCode.AUDIT_UNAVAILABLE
    assert outcome.verdict is Verdict.FAILED


def test_git_integrity_outranks_command_and_validation_results() -> None:
    head = classify_update_outcome(
        evidence(
            command_returncode=2,
            validation=None,
            validation_attempted=False,
            head_invariant=InvariantState.FAILED,
            worktree_invariant=InvariantState.FAILED,
        )
    )
    worktree = classify_update_outcome(
        evidence(
            command_returncode=2,
            validation=None,
            validation_attempted=False,
            worktree_invariant=InvariantState.FAILED,
        )
    )
    assert head.reason is ReasonCode.GIT_POSITION_CHANGED
    assert worktree.reason is ReasonCode.UNEXPECTED_FILE_CHANGES


def test_command_failure_preserves_command_returncode_and_failed_resolution() -> None:
    outcome = classify_update_outcome(
        evidence(command_returncode=7, validation=None, validation_attempted=False)
    )
    assert outcome.reason is ReasonCode.OPERATION_FAILED
    assert outcome.returncode == 7
    assert outcome.resolution is ResolutionState.FAILED


def test_success_classifies_updated_and_unchanged_results() -> None:
    updated = classify_update_outcome(evidence(changed=True))
    unchanged = classify_update_outcome(evidence(changed=False))
    assert (updated.reason, updated.verdict, updated.resolution) == (
        ReasonCode.DEPENDENCIES_UPDATED,
        Verdict.UPDATED,
        ResolutionState.UPDATED,
    )
    assert (unchanged.reason, unchanged.verdict, unchanged.resolution) == (
        ReasonCode.NO_UPDATES,
        Verdict.UNCHANGED,
        ResolutionState.NO_UPDATES,
    )
