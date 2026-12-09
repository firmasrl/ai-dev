"""FastAPI application factory.

Run in development with:  uvicorn app.main:app --reload
"""

from fastapi import FastAPI

from app import __version__
from app.api.errors import install_error_handlers
from app.api.router import api_router


def create_app() -> FastAPI:
    app = FastAPI(
        title="YourMove API",
        version=__version__,
        # Docs live under /v1 too, so the Vite dev proxy for /v1 also reaches them.
        docs_url="/v1/docs",
        redoc_url=None,
        openapi_url="/v1/openapi.json",
    )
    app.include_router(api_router)
    install_error_handlers(app)
    return app


app = create_app()
