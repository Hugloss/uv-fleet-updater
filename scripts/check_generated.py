#!/usr/bin/env python3
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    ROOT / "ux" / "openapi.json",
    ROOT / "ux" / "src" / "api" / "generated" / "schema.d.ts",
    ROOT / "ux" / "src" / "api" / "generated" / "enums.ts",
    ROOT / "src" / "uv_fleet" / "engine" / "generated" / "state-vocabulary.json",
)
GENERATORS = (
    ROOT / "scripts" / "export_openapi.py",
    ROOT / "scripts" / "generate_api_types.py",
    ROOT / "scripts" / "export_state_vocabulary.py",
)


def main() -> int:
    before = {path: path.read_bytes() if path.exists() else None for path in FILES}
    for script in GENERATORS:
        subprocess.run([sys.executable, str(script)], cwd=ROOT, check=True)
    changed = [path for path in FILES if before[path] != path.read_bytes()]
    if changed:
        print("Generated contracts were stale:", file=sys.stderr)
        for path in changed:
            print(f"  - {path.relative_to(ROOT)}", file=sys.stderr)
        print("Run `make generate` and commit the regenerated files.", file=sys.stderr)
        return 1
    print("Generated contracts are current.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
