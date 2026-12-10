"""Builds the FastAPI application."""

from fastapi import FastAPI

from app.api import router
from app.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    # Interactive docs are a development aid; they stay off in production.
    docs_on = not settings.is_production
    app = FastAPI(
        title="Marko API",
        docs_url="/docs" if docs_on else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_on else None,
    )
    app.state.settings = settings
    app.include_router(router)
    return app


app = create_app()
