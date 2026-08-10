from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles


def mount_built_ui(app: FastAPI) -> None:
    static_dir = Path(__file__).resolve().parents[1] / "static"
    if (static_dir / "index.html").is_file():
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="uv-fleet-ui")
