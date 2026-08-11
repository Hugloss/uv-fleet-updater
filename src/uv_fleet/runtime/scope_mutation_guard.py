from __future__ import annotations

from dataclasses import dataclass

from uv_fleet.core.errors import DurableStateBusy
from uv_fleet.runtime.database import LocalDatabase
from uv_fleet.runtime.execution import ExecutionCoordinator
from uv_fleet.runtime.execution.lease_contract import ExecutionTransaction
from uv_fleet.runtime.journal import Journal


@dataclass(slots=True)
class DurableScopeMutationGuard:
    """Own the rule that configured Fleet scope mutates only while runtime work is idle."""

    execution: ExecutionCoordinator
    journal: Journal

    @classmethod
    def for_database(cls, database: LocalDatabase, journal: Journal) -> "DurableScopeMutationGuard":
        return cls(ExecutionCoordinator.for_database(database), journal)

    def require_idle(self, connection: ExecutionTransaction) -> None:
        self.execution.assert_idle(connection)
        active = self.journal.read_view_from_connection(connection).active_run()
        if active is not None:
            raise DurableStateBusy(
                f"Cannot change durable fleet state while run {active.fleet_run_id} is active"
            )
