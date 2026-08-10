from uv_fleet.services.system_health import SystemHealthService


def test_health_contains_required_tools() -> None:
    health = SystemHealthService().inspect()
    names = {tool.name for tool in health.tools}
    assert {"git", "uv"}.issubset(names)
    assert "mani" not in names
