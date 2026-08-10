from __future__ import annotations

import os
from datetime import UTC, datetime
from typing import Protocol


class LeaseEnvironment(Protocol):
    def now(self) -> datetime: ...
    def process_id(self) -> int: ...
    def process_alive(self, pid: int) -> bool: ...


class SystemLeaseEnvironment:
    def now(self) -> datetime:
        return datetime.now(UTC)

    def process_id(self) -> int:
        return os.getpid()

    def process_alive(self, pid: int) -> bool:
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        return True
