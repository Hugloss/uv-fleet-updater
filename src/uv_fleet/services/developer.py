from __future__ import annotations

from pathlib import Path

from uv_fleet import __version__

REMOVED_PATHS = (
    "src/uv_fleet/engine/uv-fleet-updater.sh",
    "src/uv_fleet/engine/shell/",
    "src/uv_fleet/engine/generated/state-vocabulary.json",
    "src/uv_fleet/integrations/product_runner.py",
    "src/uv_fleet/services/operations.py",
    "tests/legacy-test.sh",
    "mani/",
    "ux/src/features/overview/hooks/useOverviewData.ts",
)


def architecture_report(root: Path | None = None) -> str:
    project_root = (root or Path(__file__).resolve().parents[3]).resolve()
    lines = [
        f"UV Fleet {__version__}",
        "",
        "WRITE PATH",
        "API -> FleetRunManager -> FleetService (admission/targets) -> CapabilityExecutor -> typed engine/adapters -> Journal",
        "",
        "READ PATH",
        "SQLite -> LocalStateReadView -> JournalReadView -> core/projections/* -> FleetSnapshot -> FastAPI -> React page hooks",
        "",
        "GENERATED FILES",
        "ux/openapi.json",
        "ux/src/api/generated/schema.d.ts",
        "ux/src/api/generated/enums.ts",
        "",
        "REMOVED / INVALID PATHS",
        *REMOVED_PATHS,
        "",
        "LARGEST APPLICATION SOURCES",
    ]
    sources: list[tuple[int, str]] = []
    for base in (project_root / "src" / "uv_fleet", project_root / "ux" / "src"):
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file() or path.suffix not in {".py", ".ts", ".tsx"}:
                continue
            if "generated" in path.parts:
                continue
            try:
                count = len(path.read_text(encoding="utf-8").splitlines())
            except UnicodeDecodeError:
                continue
            sources.append((count, str(path.relative_to(project_root))))
    for count, name in sorted(sources, reverse=True)[:10]:
        lines.append(f"{count:>5}  {name}")
    return "\n".join(lines)
