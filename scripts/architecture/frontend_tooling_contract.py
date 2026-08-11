from __future__ import annotations

import json

from architecture.common import ROOT, Violation

def check_frontend_tooling_contract() -> list[Violation]:
    violations: list[Violation] = []
    package_path = ROOT / "ux" / "package.json"
    package = json.loads(package_path.read_text(encoding="utf-8"))
    scripts = package.get("scripts", {})
    dev_dependencies = package.get("devDependencies", {})
    required_scripts = {
        "architecture:dependencies": "depcruise",
        "deadcode": "knip",
        "architecture": "architecture:dependencies",
        "check": "architecture",
    }
    for name, token in required_scripts.items():
        value = scripts.get(name, "")
        if token not in value:
            violations.append(Violation(package_path, f"npm script {name!r} must execute {token!r}"))
    for dependency in ("dependency-cruiser", "knip"):
        if dependency not in dev_dependencies:
            violations.append(Violation(package_path, f"{dependency} must be installed as an executable architecture guard"))
    for name in ("eslint.config.mjs", ".dependency-cruiser.cjs", "knip.json"):
        path = ROOT / "ux" / name
        if not path.exists():
            violations.append(Violation(path, "required executable frontend architecture guard is missing"))
    return violations


