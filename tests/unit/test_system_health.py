from types import SimpleNamespace

import pytest

from uv_fleet.core.errors import ErrorKind
from uv_fleet.core.models.background import BackgroundFailure
from uv_fleet.core.models.runtime_safety import RuntimeSafetyProof
from uv_fleet.core.vocabulary import (
    BackgroundFailureStage,
    RuntimeSafetyStatus,
    SystemHealthStatus,
    ToolStatus,
)
from uv_fleet.engine.command import CommandResult
from uv_fleet.services.system_health import SystemHealthService


def _safety(status: RuntimeSafetyStatus = RuntimeSafetyStatus.PROVEN_SAFE):
    return SimpleNamespace(refresh=lambda: RuntimeSafetyProof(status=status))


def test_health_contains_required_tools() -> None:
    health = SystemHealthService(_safety(), lambda: []).inspect()  # type: ignore[arg-type]
    names = {tool.name for tool in health.tools}
    assert {"git", "uv"}.issubset(names)
    assert "mani" not in names
    assert health.runtime_safety.effects_allowed


def test_missing_required_tool_requires_setup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("uv_fleet.services.system_health.executable", lambda _name: None)
    health = SystemHealthService(_safety(), lambda: []).inspect()  # type: ignore[arg-type]
    assert health.status is SystemHealthStatus.SETUP_REQUIRED
    assert all(tool.status is ToolStatus.MISSING for tool in health.tools)


def test_broken_tool_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("uv_fleet.services.system_health.executable", lambda name: f"/bin/{name}")
    monkeypatch.setattr(
        "uv_fleet.services.system_health.run_command",
        lambda *_args: CommandResult(returncode=1, stdout="", stderr="boom"),
    )
    health = SystemHealthService(_safety(), lambda: []).inspect()  # type: ignore[arg-type]
    assert health.status is SystemHealthStatus.SETUP_REQUIRED
    assert all(tool.status is ToolStatus.BROKEN for tool in health.tools)
    assert all(tool.detail == "boom" for tool in health.tools)


def test_unsupported_uv_version_requires_setup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("uv_fleet.services.system_health.executable", lambda name: f"/bin/{name}")
    monkeypatch.setattr(
        "uv_fleet.services.system_health.run_command",
        lambda name, *_args: CommandResult(
            returncode=0,
            stdout="uv 0.1.0" if name == "uv" else "git version 2.50.0",
            stderr="",
        ),
    )
    health = SystemHealthService(_safety(), lambda: []).inspect()  # type: ignore[arg-type]
    uv = next(tool for tool in health.tools if tool.name == "uv")
    assert uv.status is ToolStatus.VERSION_UNSUPPORTED
    assert health.status is SystemHealthStatus.SETUP_REQUIRED


def test_background_failure_degrades_health_without_blocking_runtime_proof(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("uv_fleet.services.system_health.executable", lambda name: f"/bin/{name}")
    monkeypatch.setattr(
        "uv_fleet.services.system_health.run_command",
        lambda name, *_args: CommandResult(
            returncode=0,
            stdout="uv 99.0.0" if name == "uv" else "git version 2.50.0",
            stderr="",
        ),
    )
    failure = BackgroundFailure(
        code="SCHEDULER_FAILURE",
        kind=ErrorKind.INTERNAL,
        stage=BackgroundFailureStage.WORKFLOW_SCHEDULER,
        message="scheduler failed",
    )
    health = SystemHealthService(_safety(), lambda: [failure]).inspect()  # type: ignore[arg-type]
    assert health.status is SystemHealthStatus.DEGRADED
    assert health.runtime_safety.effects_allowed
    assert health.background_failures == [failure]


def test_uv_supported_requires_parseable_semver() -> None:
    service = SystemHealthService(_safety(), lambda: [])  # type: ignore[arg-type]
    assert not service._uv_supported("uv unknown")
    assert service._missing("optional", required=False).status is ToolStatus.OPTIONAL_MISSING
