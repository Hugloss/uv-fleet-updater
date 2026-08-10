#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

from uv_fleet.api.app import create_app

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "ux" / "openapi.json"


def main() -> int:
    schema = create_app().openapi()
    OUTPUT.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
