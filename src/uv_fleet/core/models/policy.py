from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, ConfigDict, model_validator

from uv_fleet.core.identity import stable_id
from uv_fleet.core.models.enums import (
    IndexPolicy,
    PolicySource,
    PrereleaseStrategy,
    ResolutionStrategy,
    WorkspaceMode,
    WorkspaceScope,
)


class StrictPolicyModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PolicyValues(StrictPolicyModel):
    remote: str
    default_branch: str
    require_remote: bool
    test_command: str
    require_audit: bool
    fail_on_audit: bool
    audit_timeout_seconds: int
    git_timeout_seconds: int
    exclude_newer: str | None
    malware_check: bool
    workspace_mode: WorkspaceMode
    workspace_scope: WorkspaceScope
    resolution: ResolutionStrategy
    prerelease: PrereleaseStrategy
    index_policy: IndexPolicy
    uv_required_version: str | None
    min_uv_version: str
    require_python_pin: bool


class PolicySources(StrictPolicyModel):
    remote: PolicySource
    default_branch: PolicySource
    require_remote: PolicySource
    test_command: PolicySource
    require_audit: PolicySource
    fail_on_audit: PolicySource
    audit_timeout_seconds: PolicySource
    git_timeout_seconds: PolicySource
    exclude_newer: PolicySource
    malware_check: PolicySource
    workspace_mode: PolicySource
    workspace_scope: PolicySource
    resolution: PolicySource
    prerelease: PolicySource
    index_policy: PolicySource
    uv_required_version: PolicySource
    min_uv_version: PolicySource
    require_python_pin: PolicySource


class PolicySnapshot(StrictPolicyModel):
    policy_id: str
    captured_at: AwareDatetime
    values: PolicyValues
    sources: PolicySources

    @model_validator(mode="after")
    def validate_policy_id(self) -> "PolicySnapshot":
        payload = {
            "values": self.values.model_dump(mode="json"),
            "sources": self.sources.model_dump(mode="json"),
        }
        expected = stable_id("policy", payload)
        if self.policy_id != expected:
            raise ValueError("Policy snapshot policy_id does not match its canonical content")
        self._validate_source_semantics()
        return self

    def _validate_source_semantics(self) -> None:
        if self.sources.workspace_scope is not PolicySource.DERIVED:
            raise ValueError("workspace_scope policy source must be DERIVED")
        if (self.values.exclude_newer is None) != (self.sources.exclude_newer is PolicySource.ABSENT):
            raise ValueError("exclude_newer absence must match its policy source")
        if (self.values.uv_required_version is None) != (self.sources.uv_required_version is PolicySource.ABSENT):
            raise ValueError("uv_required_version absence must match its policy source")
        expected_index_source = (
            PolicySource.PROJECT
            if self.values.index_policy is IndexPolicy.PROJECT_CONFIGURED
            else PolicySource.AMBIENT_OR_DEFAULT
        )
        if self.sources.index_policy is not expected_index_source:
            raise ValueError("index_policy source does not match the effective index policy")
