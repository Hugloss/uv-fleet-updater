from __future__ import annotations

from dataclasses import dataclass

from uv_fleet.core.models.direct_attempt import DirectOperationAttempt
from uv_fleet.core.models.workflow import WorkflowExecution
from uv_fleet.runtime.execution.lease_contract import ExecutionLease
from uv_fleet.runtime.journal_view import JournalReadView


@dataclass(frozen=True, slots=True)
class RuntimeSafetyCut:
    """One transactionally consistent durable observation used to prove mutation safety.

    The cut is intentionally ephemeral: it is neither a cache nor another SSOT.  It
    contains only the durable facts needed by the invariant auditor.
    """

    durable_revision: int
    journal: JournalReadView | None
    journal_error: str | None
    active_lease: ExecutionLease | None
    direct_attempts: tuple[DirectOperationAttempt, ...]
    active_workflows: tuple[WorkflowExecution, ...]
