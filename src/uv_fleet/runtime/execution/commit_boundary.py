from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from uv_fleet.core.models.operation import OperationReport


class ExecutionOwnership(Protocol):
    """Narrow authority proof required immediately before a durable execution commit."""

    def assert_owner(self) -> None: ...


class OperationJournalWriter(Protocol):
    """Narrow journal write port used by the guarded execution commit boundary."""

    def commit_operation(self, report: OperationReport) -> None: ...


@dataclass(frozen=True, slots=True)
class ExecutionCommitBoundary:
    """Make ownership revalidation inseparable from committing adapter results.

    Adapters may run longer than the execution lease that admitted them.  A result is
    therefore not authoritative merely because the adapter returned successfully.
    Every production execution commit must pass through this boundary so ownership is
    re-proven immediately before the Journal sees the report.
    """

    journal: OperationJournalWriter

    def commit(self, owner: ExecutionOwnership, report: OperationReport) -> None:
        owner.assert_owner()
        self.journal.commit_operation(report)
