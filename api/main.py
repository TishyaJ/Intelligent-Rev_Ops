"""
FastAPI application entrypoint.
All configuration comes from api/core/config.py — no hardcoded values here.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.core.config import settings
from api.core.database import init_db
from api.frontend_handler import router as frontend_router
from api.webhook_handler import router as webhook_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup / shutdown hook.
    - Creates DB tables if they don't exist (dev convenience).
    - In production Alembic handles migrations; init_db() is a no-op if
      tables already exist.
    """
    await init_db()
    yield
    # Shutdown: nothing to close — SQLAlchemy manages the connection pool.


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # CORS: explicit origin allowlist — never "*" with credentials
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Content-Type", "Authorization"],
    )

    app.include_router(webhook_router, prefix="/webhooks", tags=["webhooks"])
    app.include_router(frontend_router, prefix="/api", tags=["frontend"])

    @app.get("/", include_in_schema=False)
    async def root():
        """Redirect humans to docs; clients should call /health."""
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url="/docs")

    @app.get("/health", tags=["ops"])
    async def health_check():
        return {
            "status": "operational",
            "version": settings.app_version,
            "debug": settings.debug,
        }

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "api.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
    )
