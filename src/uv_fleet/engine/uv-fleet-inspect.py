#!/usr/bin/env python3
"""Structured project/lock inspection for uv-fleet-updater.

Uses only the Python standard library so it can run before project dependencies
are installed. It intentionally reads standardized pyproject.toml and PEP 751
pylock.toml data, not uv.lock internals.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

NAME_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def normalize_name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).lower()


def read_toml(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def requirement_name(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    match = NAME_RE.match(value)
    return normalize_name(match.group(1)) if match else None


def declared_dependencies(data: dict[str, Any]) -> set[str]:
    result: set[str] = set()
    project = data.get("project") or {}
    for item in project.get("dependencies") or []:
        name = requirement_name(item)
        if name:
            result.add(name)
    optional = project.get("optional-dependencies") or {}
    if isinstance(optional, dict):
        for values in optional.values():
            if isinstance(values, list):
                for item in values:
                    name = requirement_name(item)
                    if name:
                        result.add(name)
    groups = data.get("dependency-groups") or {}
    if isinstance(groups, dict):
        for values in groups.values():
            if isinstance(values, list):
                for item in values:
                    name = requirement_name(item)
                    if name:
                        result.add(name)
    return result


def workspace_project_paths(root: Path, data: dict[str, Any]) -> list[Path]:
    paths = [root / "pyproject.toml"]
    workspace = (((data.get("tool") or {}).get("uv") or {}).get("workspace") or {})
    members = workspace.get("members") or []
    excludes = workspace.get("exclude") or []
    excluded: set[Path] = set()
    for pattern in excludes:
        if not isinstance(pattern, str):
            continue
        for match in glob.glob(str(root / pattern)):
            candidate = Path(match).resolve()
            if candidate.is_dir():
                candidate = candidate / "pyproject.toml"
            excluded.add(candidate.resolve())
    for pattern in members:
        if not isinstance(pattern, str):
            continue
        for match in glob.glob(str(root / pattern)):
            candidate = Path(match)
            if candidate.is_dir():
                candidate = candidate / "pyproject.toml"
            if candidate.is_file() and candidate.resolve() not in excluded:
                paths.append(candidate)
    unique: list[Path] = []
    seen: set[Path] = set()
    for path in paths:
        resolved = path.resolve()
        if resolved not in seen and path.is_file():
            seen.add(resolved)
            unique.append(path)
    return unique


def config_value(root: Path, project_data: dict[str, Any], key: str) -> Any:
    tool_uv = ((project_data.get("tool") or {}).get("uv") or {})
    if key in tool_uv:
        return tool_uv.get(key)
    uv_toml = read_toml(root / "uv.toml")
    return uv_toml.get(key)


def project_info(root: Path) -> dict[str, Any]:
    project_file = root / "pyproject.toml"
    data = read_toml(project_file)
    project = data.get("project") or {}
    direct: set[str] = set()
    project_files = workspace_project_paths(root, data)
    for path in project_files:
        direct.update(declared_dependencies(read_toml(path)))

    pin_path = root / ".python-version"
    python_pin: str | None = None
    if pin_path.is_file():
        try:
            candidate = pin_path.read_text(encoding="utf-8").strip().splitlines()[0]
            python_pin = candidate or None
        except (OSError, IndexError):
            python_pin = None

    resolution = config_value(root, data, "resolution")
    prerelease = config_value(root, data, "prerelease")
    exclude_newer = config_value(root, data, "exclude-newer")
    required_version = config_value(root, data, "required-version")
    indexes = config_value(root, data, "index")
    default_index = config_value(root, data, "default-index")

    return {
        "project_name": project.get("name", root.name),
        "requires_python": project.get("requires-python") or None,
        "python_pin": python_pin,
        "uv_required_version": required_version or None,
        "resolution": resolution or "highest",
        "resolution_source": "project" if resolution else "uv-default",
        "prerelease": prerelease or "if-necessary-or-explicit",
        "prerelease_source": "project" if prerelease else "uv-default",
        "exclude_newer": exclude_newer if exclude_newer not in (None, "") else None,
        "index_configured": bool(indexes or default_index),
        "direct_dependencies": sorted(direct),
        "direct_dependency_count": len(direct),
        "workspace_project_files": [str(path.relative_to(root)) for path in project_files],
    }


def stable(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def location_part(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    return {k: v for k, v in value.items() if k in {"url", "path", "subdirectory", "type", "commit-id", "requested-revision", "editable"}}


def source_fingerprint(pkg: dict[str, Any]) -> str:
    source: dict[str, Any] = {}
    if "index" in pkg:
        source["index"] = pkg.get("index")
    for key in ("vcs", "directory"):
        if key in pkg:
            source[key] = location_part(pkg.get(key))
    if "archive" in pkg:
        source["archive"] = location_part(pkg.get("archive"))
    return stable(source)


def artifact_fingerprint(pkg: dict[str, Any]) -> str:
    artifact: dict[str, Any] = {}
    if "archive" in pkg:
        archive = pkg.get("archive")
        if isinstance(archive, dict):
            artifact["archive"] = {k: v for k, v in archive.items() if k not in {"url", "path", "subdirectory"}}
    if "sdist" in pkg:
        artifact["sdist"] = pkg.get("sdist")
    if "wheels" in pkg:
        wheels = pkg.get("wheels")
        if isinstance(wheels, list):
            artifact["wheels"] = sorted((stable(w) for w in wheels))
        else:
            artifact["wheels"] = wheels
    return stable(artifact)


def package_map(path: Path) -> dict[str, dict[str, Any]]:
    data = read_toml(path)
    result: dict[str, dict[str, Any]] = {}
    for pkg in data.get("packages") or []:
        if not isinstance(pkg, dict) or not pkg.get("name"):
            continue
        name = normalize_name(str(pkg["name"]))
        entry = result.setdefault(name, {"versions": set(), "sources": set(), "artifacts": set()})
        if pkg.get("version") is not None:
            entry["versions"].add(str(pkg.get("version")))
        entry["sources"].add(source_fingerprint(pkg))
        entry["artifacts"].add(artifact_fingerprint(pkg))
    return result


def display_set(values: set[str]) -> str | None:
    useful = sorted(v for v in values if v not in {"", "{}", "[]"})
    return ",".join(useful) if useful else None


def diff_pylock(before: Path, after: Path, root: Path) -> dict[str, Any]:
    before_map = package_map(before)
    after_map = package_map(after)
    info = project_info(root)
    direct = set(info["direct_dependencies"])
    changes: list[dict[str, Any]] = []
    counts = {
        "packages_changed": 0,
        "added": 0,
        "removed": 0,
        "version_changes": 0,
        "source_changes": 0,
        "artifact_changes": 0,
        "artifact_only_changes": 0,
        "direct_changed": 0,
        "transitive_changed": 0,
    }

    for name in sorted(set(before_map) | set(after_map)):
        old = before_map.get(name)
        new = after_map.get(name)
        if old == new:
            continue
        counts["packages_changed"] += 1
        kind = "direct" if name in direct else "transitive"
        counts[f"{kind}_changed"] += 1
        added = old is None
        removed = new is None
        if added:
            counts["added"] += 1
        if removed:
            counts["removed"] += 1
        old_versions = old["versions"] if old else set()
        new_versions = new["versions"] if new else set()
        version_changed = old_versions != new_versions and not (added or removed)
        source_changed = (old["sources"] if old else set()) != (new["sources"] if new else set()) and not (added or removed)
        artifact_changed = (old["artifacts"] if old else set()) != (new["artifacts"] if new else set()) and not (added or removed)
        if version_changed:
            counts["version_changes"] += 1
        if source_changed:
            counts["source_changes"] += 1
        if artifact_changed:
            counts["artifact_changes"] += 1
            if not version_changed:
                counts["artifact_only_changes"] += 1
        change_kinds: list[str] = []
        if added:
            change_kinds.append("ADDED")
        if removed:
            change_kinds.append("REMOVED")
        if version_changed:
            change_kinds.append("VERSION")
        if source_changed:
            change_kinds.append("SOURCE")
        if artifact_changed:
            change_kinds.append("ARTIFACT")
        changes.append(
            {
                "name": name,
                "dependency_kind": kind,
                "before": display_set(old_versions),
                "after": display_set(new_versions),
                "changes": change_kinds or ["METADATA"],
            }
        )
    return {**counts, "changes": changes, "direct_dependency_count": len(direct)}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    info = sub.add_parser("project-info")
    info.add_argument("--repo", type=Path, default=Path.cwd())

    diff = sub.add_parser("diff")
    diff.add_argument("--repo", type=Path, default=Path.cwd())
    diff.add_argument("--before", type=Path, required=True)
    diff.add_argument("--after", type=Path, required=True)

    checksum = sub.add_parser("sha256")
    checksum.add_argument("path", type=Path)

    args = parser.parse_args()
    if args.command == "project-info":
        payload = project_info(args.repo.resolve())
    elif args.command == "diff":
        payload = diff_pylock(args.before, args.after, args.repo.resolve())
    else:
        print(sha256(args.path))
        return 0
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
