from __future__ import annotations

from pathlib import Path

from uv_fleet import __version__


def architecture_report(root: Path | None = None) -> str:
    project_root = (root or Path(__file__).resolve().parents[3]).resolve()
    lines = [
        f"UV Fleet {__version__}",
        "",
        "WRITE PATH",
        "API/CLI -> ApplicationRuntime -> FleetRunManager/CapabilityExecutor -> typed adapter -> ExecutionCommitBoundary -> Journal",
        "",
        "READ PATH",
        "SQLite -> LocalStateReadView -> JournalReadView -> pure projections -> API -> React feature hooks",
        "",
        "CURRENT OWNERS",
        "release identity: VERSION",
        "durable coordination: LocalDatabase + Journal",
        "execution ownership: runtime/execution + services/run_manager.py",
        "recovery evidence: DirectOperationAttemptStore + RepositoryReconciler",
        "frontend transport: httpTransport.ts + mutationTransport.ts",
        "",
        "GENERATED FILES",
        "ux/openapi.json",
        "ux/src/domain/api/generated/schema.d.ts",
        "ux/src/domain/api/generated/enums.ts",
        "ux/src/domain/api/generated/contracts.json",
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
