from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

from uv_fleet.core.models.campaign import DependencyCampaignPreview, DependencyCampaignRepository
from uv_fleet.core.vocabulary import DependencyKind, FleetScope, OperationAction
from uv_fleet.core.models.target import DependencyTarget
from uv_fleet.core.target_factory import dependency_target_from_input
from uv_fleet.core.projections import readiness_from_init
from uv_fleet.runtime.state import LocalState
from uv_fleet.services.repositories import RepositoryService

_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
_NORMALIZE = re.compile(r"[-_.]+")


def normalize_package(value: str) -> str:
    return _NORMALIZE.sub("-", value).lower()


def _toml(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def _requirement_names(data: dict[str, Any]) -> set[str]:
    names: set[str] = set()
    project = data.get("project") or {}
    groups: list[object] = [project.get("dependencies") or []]
    groups.extend((project.get("optional-dependencies") or {}).values())
    groups.extend((data.get("dependency-groups") or {}).values())
    for values in groups:
        if not isinstance(values, list):
            continue
        for value in values:
            if not isinstance(value, str):
                continue
            match = _NAME.match(value)
            if match:
                names.add(normalize_package(match.group(1)))
    return names


def _direct_requirement_names(repository: Path) -> set[str]:
    root = _toml(repository / "pyproject.toml")
    names = _requirement_names(root)
    workspace = ((root.get("tool") or {}).get("uv") or {}).get("workspace") or {}
    members = workspace.get("members") or []
    excluded = {str(value) for value in workspace.get("exclude") or [] if isinstance(value, str)}
    for member in members:
        if not isinstance(member, str) or member in excluded:
            continue
        for project in repository.glob(f"{member}/pyproject.toml"):
            names.update(_requirement_names(_toml(project)))
    return names


def dependency_usage(repository: Path, target: DependencyTarget) -> tuple[DependencyKind, list[str]] | None:
    package = target.package
    direct = package in _direct_requirement_names(repository)
    lock = _toml(repository / "uv.lock")
    versions = sorted(
        {
            str(item.get("version"))
            for item in lock.get("package") or []
            if isinstance(item, dict)
            and normalize_package(str(item.get("name", ""))) == package
            and item.get("version") is not None
        }
    )
    if not direct and not versions:
        return None
    return (DependencyKind.DIRECT if direct else DependencyKind.TRANSITIVE, versions)


class DependencyCampaignService:
    """Project package impact/readiness from the current durable fleet state."""

    def __init__(self, repositories: RepositoryService, state: LocalState) -> None:
        self._repositories = repositories
        self._state = state

    def preview(self, package: str) -> DependencyCampaignPreview:
        target = dependency_target_from_input(package)
        view = self._state.read_view()
        rows: list[DependencyCampaignRepository] = []
        for entry in self._repositories.list(view):
            if entry.scope is FleetScope.EXCLUDED:
                continue
            usage = dependency_usage(entry.repository.path, target)
            if usage is None:
                continue
            current = view.journal.current(entry.repository.path, OperationAction.INIT)
            readiness = readiness_from_init(
                current.report if current else None,
                current.freshness if current else None,
            )
            plan = view.journal.current(entry.repository.path, OperationAction.PLAN, target)
            plan_matches = plan is not None
            kind, versions = usage
            rows.append(
                DependencyCampaignRepository(
                    repository=entry.repository,
                    dependency_kind=kind,
                    current_versions=versions,
                    readiness_state=readiness,
                    plan_verdict=plan.report.repository_verdict if plan_matches else None,
                    plan_freshness=plan.freshness if plan_matches else None,
                )
            )
        rows.sort(key=lambda item: item.repository.name.lower())
        ready = sum(row.ready for row in rows)
        return DependencyCampaignPreview(
            target=target,
            repositories=rows,
            affected=len(rows),
            ready=ready,
            blocked=len(rows) - ready,
            safe_for_update=sum(row.safe_for_update for row in rows),
        )
