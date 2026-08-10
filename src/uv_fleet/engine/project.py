from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any

from uv_fleet.core.identity import stable_id
from uv_fleet.core.models.policy import PolicySnapshot, PolicySources, PolicyValues
from uv_fleet.core.policy import DEFAULT_ENGINE_ENV, MIN_UV_VERSION
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import (
    IndexPolicy,
    PolicySource,
    PrereleaseStrategy,
    ResolutionStrategy,
    WorkspaceMode,
    WorkspaceScope,
)


def read_pyproject(repository: Path) -> dict[str, Any]:
    path = repository / "pyproject.toml"
    if not path.is_file():
        return {}
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def project_python(repository: Path) -> tuple[str | None, str | None]:
    project = read_pyproject(repository).get("project") or {}
    requires = project.get("requires-python") if isinstance(project, dict) else None
    pin_path = repository / ".python-version"
    pin = None
    if pin_path.is_file():
        lines = pin_path.read_text(encoding="utf-8").strip().splitlines()
        pin = lines[0].strip() if lines else None
    return str(requires) if requires else None, pin or None


def policy_snapshot(repository: Path) -> PolicySnapshot:
    data = read_pyproject(repository)
    tool_uv = ((data.get("tool") or {}).get("uv") or {}) if data else {}
    env = {**DEFAULT_ENGINE_ENV, **os.environ}
    resolution, resolution_source = _choice(env.get("UV_FLEET_RESOLUTION") or env.get("UV_RESOLUTION"), tool_uv.get("resolution"), "highest")
    prerelease, prerelease_source = _choice(env.get("UV_FLEET_PRERELEASE") or env.get("UV_PRERELEASE"), tool_uv.get("prerelease"), "if-necessary-or-explicit")
    exclude_newer, exclude_source = _optional_choice(env.get("UV_FLEET_EXCLUDE_NEWER") or env.get("UV_EXCLUDE_NEWER"), tool_uv.get("exclude-newer"))
    required_version = tool_uv.get("required-version")
    required_source = PolicySource.PROJECT if required_version else PolicySource.ABSENT
    index_configured = bool(tool_uv.get("index") or tool_uv.get("default-index"))
    index_policy = IndexPolicy.PROJECT_CONFIGURED if index_configured else IndexPolicy.DEFAULT_OR_USER_CONFIG
    index_source = PolicySource.PROJECT if index_configured else PolicySource.AMBIENT_OR_DEFAULT
    workspace_mode = WorkspaceMode(env.get("UV_FLEET_WORKSPACE_MODE", "auto"))
    workspace_scope = WorkspaceScope.ALL_PACKAGES if workspace_mode is WorkspaceMode.ALL else WorkspaceScope.ROOT_ONLY
    values = PolicyValues(
        remote=env.get("UV_FLEET_REMOTE", "auto"),
        default_branch=env.get("UV_FLEET_DEFAULT_BRANCH", "auto"),
        require_remote=_bool(env.get("UV_FLEET_REQUIRE_REMOTE", "true")),
        test_command=env.get("UV_FLEET_TEST_COMMAND", "uv run --locked pytest"),
        require_audit=_bool(env.get("UV_FLEET_REQUIRE_AUDIT", "false")),
        fail_on_audit=_bool(env.get("UV_FLEET_FAIL_ON_AUDIT", "true")),
        audit_timeout_seconds=int(env.get("UV_FLEET_AUDIT_TIMEOUT", "20")),
        git_timeout_seconds=int(env.get("UV_FLEET_GIT_TIMEOUT", "30")),
        exclude_newer=str(exclude_newer) if exclude_newer else None,
        malware_check=_bool(env.get("UV_FLEET_MALWARE_CHECK", "false")),
        workspace_mode=workspace_mode,
        workspace_scope=workspace_scope,
        resolution=ResolutionStrategy(str(resolution)),
        prerelease=PrereleaseStrategy(str(prerelease)),
        index_policy=index_policy,
        uv_required_version=str(required_version) if required_version else None,
        min_uv_version=env.get("UV_FLEET_MIN_UV_VERSION", MIN_UV_VERSION),
        require_python_pin=_bool(env.get("UV_FLEET_REQUIRE_PYTHON_PIN", "false")),
    )
    fleet = PolicySource.FLEET_POLICY
    sources = PolicySources(
        remote=fleet,
        default_branch=fleet,
        require_remote=fleet,
        test_command=fleet,
        require_audit=fleet,
        fail_on_audit=fleet,
        audit_timeout_seconds=fleet,
        git_timeout_seconds=fleet,
        exclude_newer=exclude_source,
        malware_check=fleet,
        workspace_mode=fleet,
        workspace_scope=PolicySource.DERIVED,
        resolution=resolution_source,
        prerelease=prerelease_source,
        index_policy=index_source,
        uv_required_version=required_source,
        min_uv_version=fleet,
        require_python_pin=fleet,
    )
    payload = {"values": values.model_dump(mode="json"), "sources": sources.model_dump(mode="json")}
    return PolicySnapshot(policy_id=stable_id("policy", payload), captured_at=utc_now(), values=values, sources=sources)


def _choice(environment: Any, project: Any, default: Any) -> tuple[Any, PolicySource]:
    if environment not in (None, ""):
        return environment, PolicySource.UV_ENVIRONMENT
    if project not in (None, ""):
        return project, PolicySource.PROJECT
    return default, PolicySource.BUILTIN_DEFAULT


def _optional_choice(environment: Any, project: Any) -> tuple[Any, PolicySource]:
    if environment not in (None, ""):
        return environment, PolicySource.UV_ENVIRONMENT
    if project not in (None, ""):
        return project, PolicySource.PROJECT
    return None, PolicySource.ABSENT


def _bool(value: str) -> bool:
    return value.lower() in {"1", "true", "yes", "on"}
