from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from uv_fleet.core.models.enums import MigrationMode, PythonCampaignMode, UvRecipeId

_PACKAGE_NORMALIZE = re.compile(r"[-_.]+")
_PACKAGE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_TASK_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
_GROUP_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_PYTHON_PATTERN = re.compile(r"^3\.(?:1[0-9]|[89])(?:\.\d+)?$")


class DependencyTarget(BaseModel):
    """Canonical dependency campaign target shared by run and operation facts."""

    kind: Literal["dependency"] = "dependency"
    package: str

    @field_validator("package")
    @classmethod
    def normalize_package(cls, value: str) -> str:
        candidate = value.strip()
        if not candidate or not _PACKAGE_PATTERN.fullmatch(candidate):
            raise ValueError("Dependency target package must be a valid Python package name")
        return _PACKAGE_NORMALIZE.sub("-", candidate).lower()


class UvRecipeTarget(BaseModel):
    """Typed UV command intent. Arguments are argv tokens; no shell parsing is used."""

    kind: Literal["recipe"] = "recipe"
    recipe: UvRecipeId
    task: str | None = None
    args: list[str] = Field(default_factory=list, max_length=32)

    @model_validator(mode="after")
    def validate_task(self) -> "UvRecipeTarget":
        if self.recipe is UvRecipeId.RUN_TASK:
            candidate = (self.task or "").strip()
            if not candidate or not _TASK_PATTERN.fullmatch(candidate):
                raise ValueError("uv run task must be one executable token (for example pytest)")
            self.task = candidate
        elif self.task is not None or self.args:
            raise ValueError("Only RUN_TASK accepts task/args")
        return self


class DependencyGroupTarget(BaseModel):
    """Canonical dependency-group campaign intent."""

    kind: Literal["dependency_group"] = "dependency_group"
    group: str

    @field_validator("group")
    @classmethod
    def validate_group(cls, value: str) -> str:
        candidate = value.strip()
        if not candidate or not _GROUP_PATTERN.fullmatch(candidate):
            raise ValueError("Dependency group must be one simple group name")
        return candidate


class PythonTarget(BaseModel):
    """Canonical Python runtime campaign intent."""

    kind: Literal["python"] = "python"
    version: str
    mode: PythonCampaignMode = PythonCampaignMode.DEVELOPMENT

    @field_validator("version")
    @classmethod
    def validate_version(cls, value: str) -> str:
        candidate = value.strip()
        if not _PYTHON_PATTERN.fullmatch(candidate):
            raise ValueError("Python target must be a Python 3.x request such as 3.13 or 3.13.2")
        return candidate


class MigrationTarget(BaseModel):
    """Adopt-UV migration intent. Source manager is derived per repository."""

    kind: Literal["migration"] = "migration"
    mode: MigrationMode = MigrationMode.ADOPT


OperationTarget = Annotated[
    DependencyTarget | DependencyGroupTarget | PythonTarget | UvRecipeTarget | MigrationTarget,
    Field(discriminator="kind"),
]
