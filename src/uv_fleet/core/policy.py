from __future__ import annotations

MIN_UV_VERSION = "0.12.3"
DEFAULT_EXCLUSION_REASON = "Excluded by user"
DEFAULT_FLEET_PARALLELISM = 4

DEFAULT_ENGINE_ENV: dict[str, str] = {
    "UV_FLEET_REMOTE": "auto",
    "UV_FLEET_DEFAULT_BRANCH": "auto",
    "UV_FLEET_REQUIRE_REMOTE": "true",
    "UV_FLEET_TEST_COMMAND": "uv run --locked pytest",
    "UV_FLEET_REQUIRE_AUDIT": "false",
    "UV_FLEET_FAIL_ON_AUDIT": "true",
    "UV_FLEET_AUDIT_TIMEOUT": "20",
    "UV_FLEET_GIT_TIMEOUT": "30",
    "UV_FLEET_EXCLUDE_NEWER": "",
    "UV_FLEET_MALWARE_CHECK": "false",
    "UV_FLEET_WORKSPACE_MODE": "auto",
    "UV_FLEET_REPORTS": "true",
    "UV_FLEET_REPORT_HISTORY": "false",
    "UV_FLEET_MIN_UV_VERSION": MIN_UV_VERSION,
    "UV_FLEET_REQUIRE_PYTHON_PIN": "false",
    "UV_FLEET_RESOLUTION": "",
    "UV_FLEET_PRERELEASE": "",
}
