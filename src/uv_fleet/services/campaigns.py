from __future__ import annotations

import re
import tomllib
from pathlib import Path

from uv_fleet.core.models.enums import FleetScope, OperationAction, PythonCampaignMode
from uv_fleet.core.models.group_campaign import DependencyGroupCampaignPreview, DependencyGroupRepository
from uv_fleet.core.models.python_campaign import PythonCampaignPreview, PythonCampaignRepository
from uv_fleet.core.models.target import DependencyGroupTarget, PythonTarget
from uv_fleet.core.projections import readiness_from_init
from uv_fleet.runtime.state import LocalState
from uv_fleet.services.repositories import RepositoryService

_SIMPLE_REQUIRES = re.compile(r"^>=\s*[^,]+(?:\s*,\s*<[^,]+)?$")


class CampaignService:
    def __init__(self, repositories: RepositoryService, state: LocalState) -> None:
        self._repositories = repositories
        self._state = state

    def python_preview(self, target: PythonTarget) -> PythonCampaignPreview:
        state = self._state.read_view()
        rows: list[PythonCampaignRepository] = []
        for entry in self._repositories.list(state):
            if entry.scope is not FleetScope.INCLUDED:
                continue
            requires, pin = python_configuration(entry.repository.path)
            init = state.journal.current(entry.repository.path, OperationAction.INIT)
            plan = state.journal.current(entry.repository.path, OperationAction.PLAN, target)
            automatic_minimum = is_simple_requires_python(requires)
            rows.append(
                PythonCampaignRepository(
                    repository=entry.repository,
                    current_pin=pin,
                    requires_python=requires,
                    automatic_minimum_update=automatic_minimum,
                    automatic_target_eligible=(
                        target.mode is not PythonCampaignMode.MINIMUM_SUPPORTED or automatic_minimum
                    ),
                    readiness_state=readiness_from_init(
                        init.report if init else None,
                        init.freshness if init else None,
                    ),
                    plan_verdict=plan.report.repository_verdict if plan else None,
                    plan_freshness=plan.freshness if plan else None,
                )
            )
        return PythonCampaignPreview(
            target=target,
            repositories=rows,
            affected=len(rows),
            ready=sum(row.readiness_state.can_update for row in rows),
            blocked=sum(not row.readiness_state.can_update for row in rows),
            safe_for_update=sum(row.safe_for_update for row in rows),
            review_required=(
                sum(not row.automatic_minimum_update for row in rows)
                if target.mode is PythonCampaignMode.MINIMUM_SUPPORTED
                else 0
            ),
        )

    def group_preview(self, target: DependencyGroupTarget) -> DependencyGroupCampaignPreview:
        state = self._state.read_view()
        rows: list[DependencyGroupRepository] = []
        for entry in self._repositories.list(state):
            if entry.scope is not FleetScope.INCLUDED:
                continue
            packages = dependency_group_packages(entry.repository.path, target.group)
            if packages is None:
                continue
            init = state.journal.current(entry.repository.path, OperationAction.INIT)
            plan = state.journal.current(entry.repository.path, OperationAction.PLAN, target)
            rows.append(
                DependencyGroupRepository(
                    repository=entry.repository,
                    packages=packages,
                    readiness_state=readiness_from_init(
                        init.report if init else None,
                        init.freshness if init else None,
                    ),
                    plan_verdict=plan.report.repository_verdict if plan else None,
                    plan_freshness=plan.freshness if plan else None,
                )
            )
        return DependencyGroupCampaignPreview(
            target=target,
            repositories=rows,
            affected=len(rows),
            ready=sum(row.readiness_state.can_update for row in rows),
            blocked=sum(not row.readiness_state.can_update for row in rows),
            safe_for_update=sum(row.safe_for_update for row in rows),
        )


def dependency_group_packages(repository: Path, group: str) -> list[str] | None:
    path = repository / "pyproject.toml"
    if not path.is_file():
        return None
    try:
        payload = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None
    groups = payload.get("dependency-groups")
    if not isinstance(groups, dict) or group not in groups or not isinstance(groups[group], list):
        return None
    values: list[str] = []
    for item in groups[group]:
        if isinstance(item, str):
            values.append(item)
        elif isinstance(item, dict) and isinstance(item.get("include-group"), str):
            values.append(f"@{item['include-group']}")
    return values


def python_configuration(repository: Path) -> tuple[str | None, str | None]:
    requires: str | None = None
    path = repository / "pyproject.toml"
    if path.is_file():
        try:
            payload = tomllib.loads(path.read_text(encoding="utf-8"))
            project = payload.get("project")
            if isinstance(project, dict) and isinstance(project.get("requires-python"), str):
                requires = project["requires-python"]
        except (OSError, tomllib.TOMLDecodeError):
            pass
    pin_path = repository / ".python-version"
    pin = pin_path.read_text(encoding="utf-8").strip() if pin_path.is_file() else None
    return requires, pin


def is_simple_requires_python(value: str | None) -> bool:
    return value is not None and bool(_SIMPLE_REQUIRES.fullmatch(value.strip()))
