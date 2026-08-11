from __future__ import annotations

from uv_fleet.core.effect_attempts import (
    quarantines_repository,
    require_effect_attempt_transition,
    retry_safe,
    status_for_reconciliation,
)
from uv_fleet.core.vocabulary import CommandSafety, EffectAttemptStatus, ReconciliationOutcome


def test_effect_attempt_policy_maps_every_reconciliation_outcome() -> None:
    assert (
        status_for_reconciliation(ReconciliationOutcome.CONFIRMED_APPLIED)
        is EffectAttemptStatus.COMPLETED
    )
    assert (
        status_for_reconciliation(ReconciliationOutcome.CONFIRMED_NOT_APPLIED)
        is EffectAttemptStatus.CONFIRMED_NOT_APPLIED
    )
    assert (
        status_for_reconciliation(ReconciliationOutcome.PARTIALLY_APPLIED)
        is EffectAttemptStatus.PARTIALLY_APPLIED
    )
    assert (
        status_for_reconciliation(ReconciliationOutcome.INDETERMINATE)
        is EffectAttemptStatus.INDETERMINATE
    )


def test_effect_attempt_policy_allows_explicit_idempotent_transition() -> None:
    require_effect_attempt_transition(
        EffectAttemptStatus.RECONCILING,
        EffectAttemptStatus.RECONCILING,
        allow_same=True,
    )


def test_effect_attempt_policy_centralizes_quarantine_and_retry_rules() -> None:
    assert quarantines_repository(
        EffectAttemptStatus.OUTCOME_UNKNOWN,
        CommandSafety.WORKTREE_MUTATION,
    )
    assert not quarantines_repository(
        EffectAttemptStatus.OUTCOME_UNKNOWN,
        CommandSafety.READ_ONLY,
    )
    assert retry_safe(EffectAttemptStatus.CONFIRMED_NOT_APPLIED)
    assert not retry_safe(EffectAttemptStatus.INDETERMINATE)
