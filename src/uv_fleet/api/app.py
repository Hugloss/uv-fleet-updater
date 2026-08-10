from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from uv_fleet import __version__
from uv_fleet.api.routes import capabilities, filesystem, fleet, health, locations, privacy, repositories, workflows
from uv_fleet.api.dependencies import workflow_scheduler
from uv_fleet.api.security import LocalOnlySecurityHeadersMiddleware
from uv_fleet.api.ui import mount_built_ui


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    scheduler = workflow_scheduler()
    scheduler.start()
    try:
        yield
    finally:
        scheduler.stop()


def create_app() -> FastAPI:
    app = FastAPI(title="UV Fleet API", version=__version__, lifespan=_lifespan)
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["127.0.0.1", "localhost", "::1", "testserver"],
    )
    app.add_middleware(LocalOnlySecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type"],
    )
    app.include_router(health.router, prefix="/api")
    app.include_router(capabilities.router, prefix="/api")
    app.include_router(privacy.router, prefix="/api")
    app.include_router(filesystem.router, prefix="/api")
    app.include_router(locations.router, prefix="/api")
    app.include_router(repositories.router, prefix="/api")
    app.include_router(fleet.router, prefix="/api")
    app.include_router(workflows.router, prefix="/api")
    mount_built_ui(app)
    return app


app = create_app()
