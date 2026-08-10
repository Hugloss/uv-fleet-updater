from __future__ import annotations

from typing import TypeVar

from pydantic import ValidationError

from uv_fleet.core.errors import InvalidRequest
from uv_fleet.core.models.target import DependencyGroupTarget, DependencyTarget, PythonTarget
from uv_fleet.core.vocabulary import PythonCampaignMode

TargetModel = TypeVar("TargetModel", DependencyTarget, DependencyGroupTarget, PythonTarget)


def dependency_target_from_input(package: str) -> DependencyTarget:
    return _validated(DependencyTarget, package=package)


def dependency_group_target_from_input(group: str) -> DependencyGroupTarget:
    return _validated(DependencyGroupTarget, group=group)


def python_target_from_input(version: str, *, minimum_supported: bool) -> PythonTarget:
    return _validated(
        PythonTarget,
        version=version,
        mode=(
            PythonCampaignMode.MINIMUM_SUPPORTED
            if minimum_supported
            else PythonCampaignMode.DEVELOPMENT
        ),
    )


def _validated(model: type[TargetModel], **values: object) -> TargetModel:
    try:
        return model(**values)
    except ValidationError as exc:
        message = exc.errors(include_url=False)[0].get("msg", "Invalid target")
        raise InvalidRequest(str(message)) from exc
