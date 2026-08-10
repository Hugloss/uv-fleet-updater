#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST_ASSETS = ROOT / "ux" / "dist" / "assets"
SOURCE_STYLES = ROOT / "ux" / "src" / "styles"
CSS_BUDGET_BYTES = 125 * 1024


def css_files() -> list[Path]:
    built = sorted(DIST_ASSETS.glob("*.css")) if DIST_ASSETS.exists() else []
    return built or sorted(SOURCE_STYLES.glob("*.css"))


def main() -> int:
    files = css_files()
    if not files:
        print("CSS budget check failed: no CSS files found")
        return 1
    total = sum(path.stat().st_size for path in files)
    source = "built" if DIST_ASSETS.exists() and any(DIST_ASSETS.glob("*.css")) else "source"
    print(f"CSS budget ({source}): {total} / {CSS_BUDGET_BYTES} bytes")
    if total > CSS_BUDGET_BYTES:
        print("CSS budget exceeded")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
