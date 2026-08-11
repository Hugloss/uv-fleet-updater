from __future__ import annotations

import json
import tomllib

from architecture.common import PYTHON_ROOT, ROOT, Violation


def check_policy_default_consistency() -> list[Violation]:
    from uv_fleet.core.policy import DEFAULT_EXCLUSION_REASON, DEFAULT_ENGINE_ENV
    from uv_fleet.runtime.exclusions import DEFAULT_REASON

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    required_uv = project.get("tool", {}).get("uv", {}).get("required-version")
    expected_required = f">={DEFAULT_ENGINE_ENV['UV_FLEET_MIN_UV_VERSION']}"
    violations: list[Violation] = []
    if required_uv != expected_required:
        violations.append(Violation(ROOT / "pyproject.toml", f"tool.uv.required-version must be {expected_required!r}"))
    if DEFAULT_REASON != DEFAULT_EXCLUSION_REASON:
        violations.append(Violation(PYTHON_ROOT / "runtime" / "exclusions.py", "default exclusion reason drifted from core policy"))
    return violations


def check_release_version_consistency() -> list[Violation]:
    from uv_fleet import __version__

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    frontend = json.loads((ROOT / "ux" / "package.json").read_text(encoding="utf-8"))
    openapi = json.loads((ROOT / "ux" / "openapi.json").read_text(encoding="utf-8"))
    version_file = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    versions = {
        "package": __version__,
        "pyproject": str(project["project"]["version"]),
        "frontend": str(frontend.get("version")),
        "openapi": str(openapi.get("info", {}).get("version")),
        "VERSION": version_file,
    }
    if len(set(versions.values())) == 1:
        return []
    rendered = ", ".join(f"{name}={value}" for name, value in versions.items())
    return [Violation(ROOT / "VERSION", f"release version drift detected: {rendered}")]
