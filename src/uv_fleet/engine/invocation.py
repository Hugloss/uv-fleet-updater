from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


@dataclass(frozen=True, slots=True)
class EngineInvocation:
    """Typed application-to-standalone-engine boundary."""

    repository: Path
    report_dir: Path
    operation_id: str
    fleet_run_id: str | None
    started_at: str
    action: str
    package: str | None = None
    review_branch: str | None = None
    review_message: str | None = None

    def environment(self, defaults: Mapping[str, str]) -> dict[str, str]:
        environment = os.environ.copy()
        for key, value in defaults.items():
            environment.setdefault(key, value)
        environment.update(
            {
                "UV_FLEET_WORKSPACE_ROOT": str(self.repository.parent),
                "UV_FLEET_REPORTS": "true",
                "UV_FLEET_REPORT_HISTORY": "false",
                "UV_FLEET_REPORT_DIR": str(self.report_dir),
                "UV_FLEET_OPERATION_ID": self.operation_id,
                "UV_FLEET_OPERATION_STARTED_AT": self.started_at,
                "UV_FLEET_FLEET_RUN_ID": self.fleet_run_id or "",
                "UV_FLEET_PACKAGE": self.package or "",
            }
        )
        if self.review_branch is not None:
            environment["UV_FLEET_REVIEW_BRANCH"] = self.review_branch
        if self.review_message is not None:
            environment["UV_FLEET_REVIEW_MESSAGE"] = self.review_message
        return environment
