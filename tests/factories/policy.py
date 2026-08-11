from __future__ import annotations

from uv_fleet.core.identity import stable_id
from uv_fleet.core.models.policy import PolicySnapshot, PolicySources, PolicyValues
from uv_fleet.core.time import utc_now
from uv_fleet.core.vocabulary import (
    IndexPolicy,
    PolicySource,
    PrereleaseStrategy,
    ResolutionStrategy,
    WorkspaceMode,
    WorkspaceScope,
)


def make_policy_snapshot() -> PolicySnapshot:
    values = PolicyValues(
        remote="auto",
        default_branch="auto",
        require_remote=True,
        test_command="uv run --locked pytest",
        require_audit=False,
        fail_on_audit=True,
        audit_timeout_seconds=20,
        git_timeout_seconds=30,
        exclude_newer=None,
        malware_check=False,
        workspace_mode=WorkspaceMode.AUTO,
        workspace_scope=WorkspaceScope.ROOT_ONLY,
        resolution=ResolutionStrategy.HIGHEST,
        prerelease=PrereleaseStrategy.IF_NECESSARY_OR_EXPLICIT,
        index_policy=IndexPolicy.DEFAULT_OR_USER_CONFIG,
        uv_required_version=None,
        min_uv_version="0.10.0",
        require_python_pin=False,
    )
    sources = PolicySources(
        remote=PolicySource.FLEET_POLICY,
        default_branch=PolicySource.FLEET_POLICY,
        require_remote=PolicySource.FLEET_POLICY,
        test_command=PolicySource.FLEET_POLICY,
        require_audit=PolicySource.FLEET_POLICY,
        fail_on_audit=PolicySource.FLEET_POLICY,
        audit_timeout_seconds=PolicySource.FLEET_POLICY,
        git_timeout_seconds=PolicySource.FLEET_POLICY,
        exclude_newer=PolicySource.ABSENT,
        malware_check=PolicySource.FLEET_POLICY,
        workspace_mode=PolicySource.FLEET_POLICY,
        workspace_scope=PolicySource.DERIVED,
        resolution=PolicySource.BUILTIN_DEFAULT,
        prerelease=PolicySource.BUILTIN_DEFAULT,
        index_policy=PolicySource.AMBIENT_OR_DEFAULT,
        uv_required_version=PolicySource.ABSENT,
        min_uv_version=PolicySource.FLEET_POLICY,
        require_python_pin=PolicySource.FLEET_POLICY,
    )
    payload = {
        "values": values.model_dump(mode="json"),
        "sources": sources.model_dump(mode="json"),
    }
    return PolicySnapshot(
        policy_id=stable_id("policy", payload),
        captured_at=utc_now(),
        values=values,
        sources=sources,
    )
