from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from uv_fleet import __version__
from uv_fleet.api.routes import (
    capabilities,
    filesystem,
    fleet_campaigns,
    fleet_command_center,
    fleet_migration,
    fleet_runs,
    fleet_security,
    fleet_snapshot,
    health,
    locations,
    privacy,
    recovery,
    repositories,
    workflows,
)
from uv_fleet.api.dependencies import application
from uv_fleet.api.errors import (
    common_error_responses,
    domain_exception_handler,
    http_exception_handler,
    validation_exception_handler,
)
from uv_fleet.api.correlation import RequestCorrelationMiddleware
from uv_fleet.core.errors import FleetDomainError
from uv_fleet.api.security import LocalOnlySecurityHeadersMiddleware
from uv_fleet.api.ui import mount_built_ui


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    runtime = application()
    runtime.start_background()
    try:
        yield
    finally:
        runtime.shutdown(wait_for_runs=False)


def create_app() -> FastAPI:
    app = FastAPI(title="UV Fleet API", version=__version__, lifespan=_lifespan)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(FleetDomainError, domain_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_middleware(RequestCorrelationMiddleware)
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
        expose_headers=["X-Request-ID"],
    )
    app.include_router(health.router, prefix="/api", responses=common_error_responses())
    app.include_router(capabilities.router, prefix="/api", responses=common_error_responses())
    app.include_router(privacy.router, prefix="/api", responses=common_error_responses())
    app.include_router(filesystem.router, prefix="/api", responses=common_error_responses())
    app.include_router(locations.router, prefix="/api", responses=common_error_responses())
    app.include_router(repositories.router, prefix="/api", responses=common_error_responses())
    app.include_router(fleet_snapshot.router, prefix="/api", responses=common_error_responses())
    app.include_router(fleet_campaigns.router, prefix="/api", responses=common_error_responses())
    app.include_router(fleet_command_center.router, prefix="/api", responses=common_error_responses())
    app.include_router(fleet_security.router, prefix="/api", responses=common_error_responses())
    app.include_router(fleet_migration.router, prefix="/api", responses=common_error_responses())
    app.include_router(fleet_runs.router, prefix="/api", responses=common_error_responses())
    app.include_router(workflows.router, prefix="/api", responses=common_error_responses())
    app.include_router(recovery.router, prefix="/api", responses=common_error_responses())
    mount_built_ui(app)
    return app


app = create_app()
