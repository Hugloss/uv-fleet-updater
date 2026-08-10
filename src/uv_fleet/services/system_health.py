import re

from uv_fleet.core.vocabulary import SystemHealthStatus, ToolHealthReason, ToolStatus
from uv_fleet.core.models.tool_health import SystemHealth, ToolHealth
from uv_fleet.core.policy import MIN_UV_VERSION
from uv_fleet.engine.command import executable, run_command

MIN_UV_VERSION_PARTS = tuple(int(part) for part in MIN_UV_VERSION.split("."))
VERSION_RE = re.compile(r"(\d+)\.(\d+)\.(\d+)")


class SystemHealthService:
    REQUIRED = ("git", "uv")
    OPTIONAL: tuple[str, ...] = ()

    def inspect(self) -> SystemHealth:
        tools = [self._inspect_tool(name, required=True) for name in self.REQUIRED]
        tools.extend(self._inspect_tool(name, required=False) for name in self.OPTIONAL)
        blocked = any(tool.required and tool.status is not ToolStatus.READY for tool in tools)
        return SystemHealth(
            status=SystemHealthStatus.SETUP_REQUIRED if blocked else SystemHealthStatus.READY,
            tools=tools,
        )

    def _inspect_tool(self, name: str, *, required: bool) -> ToolHealth:
        if executable(name) is None:
            return self._missing(name, required=required)
        result = run_command(name, "--version")
        if result.returncode != 0:
            return ToolHealth(
                name=name,
                required=required,
                status=ToolStatus.BROKEN,
                reason_code=ToolHealthReason.TOOL_BROKEN,
                detail=result.stderr or None,
            )
        if name == "uv" and not self._uv_supported(result.stdout):
            return ToolHealth(
                name=name,
                required=True,
                status=ToolStatus.VERSION_UNSUPPORTED,
                version=result.stdout,
                reason_code=ToolHealthReason.UV_VERSION_UNSUPPORTED,
            )
        return ToolHealth(name=name, required=required, status=ToolStatus.READY, version=result.stdout)

    @staticmethod
    def _missing(name: str, *, required: bool) -> ToolHealth:
        status = ToolStatus.MISSING if required else ToolStatus.OPTIONAL_MISSING
        return ToolHealth(
            name=name,
            required=required,
            status=status,
            reason_code=(
                ToolHealthReason.TOOL_MISSING
                if required
                else ToolHealthReason.OPTIONAL_TOOL_MISSING
            ),
        )

    @staticmethod
    def _uv_supported(output: str) -> bool:
        match = VERSION_RE.search(output)
        if match is None:
            return False
        current = tuple(int(part) for part in match.groups())
        return current >= MIN_UV_VERSION_PARTS
