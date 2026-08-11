from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from uv_fleet.core.models.provenance import RepositoryStateFingerprint
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import ReconciliationOutcome


class RepositoryReconciliation(BaseModel):
    """Evidence-based classification of one uncertain external repository effect."""

    model_config = ConfigDict(extra="forbid")

    outcome: ReconciliationOutcome
    reason: str = Field(min_length=1)
    baseline: RepositoryStateFingerprint
    current: RepositoryStateFingerprint | None = None
    journal_report_present: bool = False
    reconciled_at: AwareDatetime = Field(default_factory=utc_now)

    @property
    def retry_safe(self) -> bool:
        return self.outcome is ReconciliationOutcome.CONFIRMED_NOT_APPLIED

    @property
    def requires_operator(self) -> bool:
        return self.outcome in {
            ReconciliationOutcome.PARTIALLY_APPLIED,
            ReconciliationOutcome.INDETERMINATE,
        }
