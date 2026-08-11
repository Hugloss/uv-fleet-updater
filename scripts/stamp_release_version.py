#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION_FILE = ROOT / "VERSION"
PYPROJECT = ROOT / "pyproject.toml"
PYTHON_VERSION = ROOT / "src" / "uv_fleet" / "__init__.py"
UX_PACKAGE = ROOT / "ux" / "package.json"
OPENAPI = ROOT / "ux" / "openapi.json"


def canonical_version() -> str:
    value = VERSION_FILE.read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+", value):
        raise ValueError(f"VERSION must contain a semantic x.y.z release, got {value!r}")
    return value


def observed_versions() -> dict[str, str | None]:
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    package = json.loads(UX_PACKAGE.read_text(encoding="utf-8"))
    python_match = re.search(
        r'^__version__\s*=\s*["\']([^"\']+)["\']\s*$',
        PYTHON_VERSION.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    openapi_version: str | None = None
    if OPENAPI.is_file():
        payload = json.loads(OPENAPI.read_text(encoding="utf-8"))
        value = payload.get("info", {}).get("version")
        openapi_version = value if isinstance(value, str) else None
    return {
        "VERSION": VERSION_FILE.read_text(encoding="utf-8").strip(),
        "pyproject": str(project["project"]["version"]),
        "python": python_match.group(1) if python_match else None,
        "ux": str(package.get("version")) if package.get("version") is not None else None,
        "openapi": openapi_version,
    }


def check() -> int:
    expected = canonical_version()
    versions = observed_versions()
    drift = {name: value for name, value in versions.items() if value != expected}
    if not drift:
        print(f"Release identity is consistent at {expected}")
        return 0
    rendered = ", ".join(f"{name}={value!r}" for name, value in drift.items())
    print(f"Release identity drift: expected {expected}; {rendered}")
    return 1


def stamp() -> None:
    version = canonical_version()

    pyproject_text = PYPROJECT.read_text(encoding="utf-8")
    pyproject_text, count = re.subn(
        r'(?m)^(version\s*=\s*)["\'][^"\']+["\']\s*$',
        rf'\1"{version}"',
        pyproject_text,
        count=1,
    )
    if count != 1:
        raise RuntimeError("Could not update [project].version in pyproject.toml")
    PYPROJECT.write_text(pyproject_text, encoding="utf-8")

    python_text = PYTHON_VERSION.read_text(encoding="utf-8")
    python_text, count = re.subn(
        r'(?m)^(__version__\s*=\s*)["\'][^"\']+["\']\s*$',
        rf'\1"{version}"',
        python_text,
        count=1,
    )
    if count != 1:
        raise RuntimeError("Could not update uv_fleet.__version__")
    PYTHON_VERSION.write_text(python_text, encoding="utf-8")

    package = json.loads(UX_PACKAGE.read_text(encoding="utf-8"))
    package["version"] = version
    UX_PACKAGE.write_text(json.dumps(package, indent=2) + "\n", encoding="utf-8")
    print(f"Stamped source release identity to {version}; regenerate OpenAPI/contracts next")


def main() -> int:
    parser = argparse.ArgumentParser(description="Stamp/check UV Fleet release identity from VERSION")
    parser.add_argument("mode", choices=("stamp", "check"))
    args = parser.parse_args()
    if args.mode == "stamp":
        stamp()
        return 0
    return check()


if __name__ == "__main__":
    raise SystemExit(main())
