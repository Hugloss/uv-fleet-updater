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

    eslint_version = dev_dependencies.get("eslint", "")
    eslint_js_version = dev_dependencies.get("@eslint/js", "")
    jsx_a11y_version = dev_dependencies.get("eslint-plugin-jsx-a11y", "")
    if eslint_version != eslint_js_version:
        violations.append(
            Violation(
                package_path,
                "eslint and @eslint/js must stay on the same exact release",
            )
        )
    if jsx_a11y_version == "6.10.2" and not eslint_version.startswith("9."):
        violations.append(
            Violation(
                package_path,
                "eslint-plugin-jsx-a11y 6.10.2 declares ESLint support only through v9; keep the root ESLint toolchain on v9 until the plugin peer range changes",
            )
        )

    jsx_a11y_override = package.get("overrides", {}).get("eslint-plugin-jsx-a11y", {})
    if jsx_a11y_override.get("eslint") != "$eslint":
        violations.append(
            Violation(
                package_path,
                "keep the scoped eslint-plugin-jsx-a11y override bound to the exact compatible top-level eslint dependency",
            )
        )

    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    npmrc = (ROOT / "ux" / ".npmrc").read_text(encoding="utf-8")
    install_surfaces = "\n".join([*map(str, scripts.values()), makefile, npmrc])
    if "legacy-peer-deps" in install_surfaces:
        violations.append(
            Violation(
                package_path,
                "do not loosen npm peer validation globally; keep the root peer graph compatible and resolution narrowly scoped",
            )
        )
    for target in ("cd ux && npm install", "cd ux && npm install --package-lock-only"):
        if target not in makefile:
            violations.append(
                Violation(
                    ROOT / "Makefile",
                    f"local npm setup must keep the normal install contract {target!r}",
                )
            )

    for name in ("eslint.config.mjs", ".dependency-cruiser.cjs", "knip.json"):
        path = ROOT / "ux" / name
        if not path.exists():
            violations.append(Violation(path, "required executable frontend architecture guard is missing"))
    return violations


