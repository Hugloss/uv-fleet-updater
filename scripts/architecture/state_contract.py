from __future__ import annotations

import re
from types import NoneType
from typing import get_args

from architecture.common import PYTHON_ROOT, Violation


def typed_state_expectations() -> tuple[tuple[type[object], str, object], ...]:
    from uv_fleet.core.vocabulary import (
        AuditState,
        CheckState,
        DependencyChangeKind,
        FileState,
        GitBranchState,
        GitFinalState,
        InvariantState,
        LockDriftState,
        LockPresenceState,
        PythonPinReadiness,
        ReadinessCheckState,
        RemoteState,
        ResolutionState,
        SafeGitPreparationState,
        SnapshotState,
        UvCompatibilityState,
        ValidationState,
        WorktreeState,
    )
    from uv_fleet.core.models.operation import (
        DependencyChange,
        DependencyResult,
        GitResult,
        ReadinessChecks,
        ToolchainResult,
        ValidationResult,
    )

    return (
        (ReadinessChecks, "project", ReadinessCheckState),
        (ReadinessChecks, "tools", ReadinessCheckState),
        (ReadinessChecks, "working_tree", WorktreeState),
        (ReadinessChecks, "branch_state", GitBranchState),
        (ReadinessChecks, "remote_state", RemoteState),
        (ReadinessChecks, "uv_lock", LockPresenceState),
        (ReadinessChecks, "python_pin", PythonPinReadiness),
        (ReadinessChecks, "safe_git_preparation", SafeGitPreparationState),
        (ToolchainResult, "uv_status", UvCompatibilityState),
        (GitResult, "branch_state", GitBranchState),
        (GitResult, "initial_state", WorktreeState),
        (GitResult, "remote_state", RemoteState),
        (GitResult, "final_state", GitFinalState),
        (GitResult, "head_invariant", InvariantState),
        (GitResult, "worktree_invariant", InvariantState),
        (DependencyResult, "resolution", ResolutionState),
        (DependencyResult, "pyproject_toml", FileState),
        (DependencyResult, "uv_lock", FileState),
        (DependencyResult, "lock_drift", LockDriftState),
        (DependencyResult, "standard_snapshot", SnapshotState),
        (ValidationResult, "environment_sync", CheckState),
        (ValidationResult, "lockfile", ValidationState),
        (ValidationResult, "environment", ValidationState),
        (ValidationResult, "security_audit", AuditState),
        (ValidationResult, "tests", CheckState),
        (DependencyChange, "changes", list[DependencyChangeKind]),
    )


def check_local_state_semantics() -> list[Violation]:
    vocabulary_root = PYTHON_ROOT / "core" / "vocabulary"
    capabilities_path = PYTHON_ROOT / "core" / "capabilities.py"
    semantic_enums = ("Verdict", "ReadinessState", "FleetVerdict", "FleetRunStatus", "OperationAction")
    violations: list[Violation] = []
    for path in PYTHON_ROOT.rglob("*.py"):
        if vocabulary_root in path.parents or "engine" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        for enum_name in semantic_enums:
            if enum_name == "OperationAction" and path == capabilities_path:
                continue
            if re.search(rf"\{{\s*{enum_name}\.", text):
                owner = "core/capabilities.py" if enum_name == "OperationAction" else "core/vocabulary domain properties"
                violations.append(Violation(path, f"{enum_name} semantic sets belong in {owner}"))
    return violations


def check_nullable_value_contract() -> list[Violation]:
    from uv_fleet.core.models.explanation import GitEvidence
    from uv_fleet.core.models.operation import (
        DependencyChange,
        GitResult,
        PythonRuntimeResult,
        ReadinessChecks,
        ToolchainResult,
    )
    from uv_fleet.core.models.policy import PolicyValues

    expected_nullable = (
        (ReadinessChecks, "branch"),
        (ReadinessChecks, "default_branch"),
        (ReadinessChecks, "remote_name"),
        (ToolchainResult, "uv_fleet_updater"),
        (ToolchainResult, "uv"),
        (ToolchainResult, "git"),
        (ToolchainResult, "python"),
        (PythonRuntimeResult, "requires"),
        (PythonRuntimeResult, "pin"),
        (PythonRuntimeResult, "selected"),
        (PolicyValues, "exclude_newer"),
        (PolicyValues, "uv_required_version"),
        (GitResult, "branch"),
        (GitResult, "remote_name"),
        (GitResult, "default_branch"),
        (GitResult, "head_before"),
        (GitResult, "head_after"),
        (DependencyChange, "before"),
        (DependencyChange, "after"),
        (GitEvidence, "branch"),
        (GitEvidence, "default_branch"),
    )
    violations: list[Violation] = []
    model_path = PYTHON_ROOT / "core" / "models" / "operation.py"
    for model, field_name in expected_nullable:
        field = model.model_fields[field_name]
        if NoneType not in get_args(field.annotation):
            violations.append(Violation(model_path, f"{model.__name__}.{field_name} must use null for absent values"))
        if isinstance(field.default, str) and field.default in {"UNKNOWN", "NONE", "NOT_CHECKED", "NOT_DECLARED", "UNPINNED", "NOT_CONFIGURED", "-"}:
            violations.append(Violation(model_path, f"{model.__name__}.{field_name} must not use a sentinel string default"))
    return violations


def check_machine_value_sentinels() -> list[Violation]:
    operation_path = PYTHON_ROOT / "core" / "models" / "operation.py"
    inspector_path = PYTHON_ROOT / "engine" / "uv-fleet-inspect.py"
    forbidden = ("NOT_DECLARED", "UNPINNED", "NOT_CONFIGURED")
    violations: list[Violation] = []
    for path in (operation_path, inspector_path):
        text = path.read_text(encoding="utf-8")
        for token in forbidden:
            if f'"{token}"' in text:
                violations.append(Violation(path, f"value sentinel {token} is forbidden; use null plus typed state"))

    engine_path = PYTHON_ROOT / "engine" / "uv-fleet-updater.sh"
    engine_text = engine_path.read_text(encoding="utf-8")
    forbidden_engine_fragments = (
        'REPORT_REQUIRES_PYTHON="UNKNOWN"',
        'REPORT_PYTHON_PIN="UNPINNED"',
        'REPORT_PYTHON_SELECTED="NOT_CHECKED"',
        'REPORT_UV_REQUIRED_VERSION="NOT_CONFIGURED"',
        'REPORT_REMOTE_NAME="NONE"',
        '"branch": "NOT_CHECKED"',
        '"remote_name": "NOT_CHECKED"',
        '"default_branch": "NOT_CHECKED"',
    )
    for fragment in forbidden_engine_fragments:
        if fragment in engine_text:
            violations.append(Violation(engine_path, f"engine machine values must use null instead of sentinel: {fragment}"))
    return violations

def check_typed_state_contract() -> list[Violation]:
    model_path = PYTHON_ROOT / "core" / "models" / "operation.py"
    violations: list[Violation] = []
    for model, field_name, expected_annotation in typed_state_expectations():
        actual = model.model_fields[field_name].annotation
        if actual != expected_annotation:
            violations.append(
                Violation(
                    model_path,
                    f"{model.__name__}.{field_name} must use {expected_annotation!r}; got {actual!r}",
                )
            )
    violations.extend(check_local_state_semantics())
    violations.extend(check_nullable_value_contract())
    violations.extend(check_machine_value_sentinels())
    return violations
