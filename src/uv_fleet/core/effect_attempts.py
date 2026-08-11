from __future__ import annotations

from uv_fleet.core.errors import StateConflict
from uv_fleet.core.vocabulary import CommandSafety, EffectAttemptStatus, ReconciliationOutcome

_ALLOWED_TRANSITIONS: dict[EffectAttemptStatus, frozenset[EffectAttemptStatus]] = {
    EffectAttemptStatus.CLAIMED: frozenset({
        EffectAttemptStatus.EFFECT_STARTED,
        EffectAttemptStatus.CONFIRMED_NOT_APPLIED,
    }),
    EffectAttemptStatus.EFFECT_STARTED: frozenset({
        EffectAttemptStatus.COMPLETED,
        EffectAttemptStatus.OUTCOME_UNKNOWN,
    }),
    EffectAttemptStatus.OUTCOME_UNKNOWN: frozenset({
        EffectAttemptStatus.COMPLETED,
        EffectAttemptStatus.RECONCILING,
    }),
    EffectAttemptStatus.RECONCILING: frozenset({
        EffectAttemptStatus.COMPLETED,
        EffectAttemptStatus.RECONCILING,
        EffectAttemptStatus.CONFIRMED_NOT_APPLIED,
        EffectAttemptStatus.PARTIALLY_APPLIED,
        EffectAttemptStatus.INDETERMINATE,
    }),
    EffectAttemptStatus.PARTIALLY_APPLIED: frozenset({
        EffectAttemptStatus.RECONCILING,
        EffectAttemptStatus.ACKNOWLEDGED,
    }),
    EffectAttemptStatus.INDETERMINATE: frozenset({
        EffectAttemptStatus.RECONCILING,
        EffectAttemptStatus.ACKNOWLEDGED,
    }),
    EffectAttemptStatus.COMPLETED: frozenset(),
    EffectAttemptStatus.CONFIRMED_NOT_APPLIED: frozenset(),
    EffectAttemptStatus.ACKNOWLEDGED: frozenset(),
}


def require_effect_attempt_transition(
    current: EffectAttemptStatus,
    target: EffectAttemptStatus,
    *,
    allow_same: bool = False,
) -> None:
    """Validate the one repository-effect lifecycle shared by direct and Fleet execution."""
    if allow_same and current is target:
        return
    if target not in _ALLOWED_TRANSITIONS[current]:
        raise StateConflict(
            f"Effect attempt cannot transition from {current.value} to {target.value}"
        )


def status_for_reconciliation(outcome: ReconciliationOutcome) -> EffectAttemptStatus:
    if outcome is ReconciliationOutcome.CONFIRMED_APPLIED:
        return EffectAttemptStatus.COMPLETED
    if outcome is ReconciliationOutcome.CONFIRMED_NOT_APPLIED:
        return EffectAttemptStatus.CONFIRMED_NOT_APPLIED
    if outcome is ReconciliationOutcome.PARTIALLY_APPLIED:
        return EffectAttemptStatus.PARTIALLY_APPLIED
    return EffectAttemptStatus.INDETERMINATE


def quarantines_repository(status: EffectAttemptStatus, safety: CommandSafety) -> bool:
    return safety is not CommandSafety.READ_ONLY and status in {
        EffectAttemptStatus.OUTCOME_UNKNOWN,
        EffectAttemptStatus.RECONCILING,
        EffectAttemptStatus.PARTIALLY_APPLIED,
        EffectAttemptStatus.INDETERMINATE,
    }


def retry_safe(status: EffectAttemptStatus) -> bool:
    return status is EffectAttemptStatus.CONFIRMED_NOT_APPLIED
