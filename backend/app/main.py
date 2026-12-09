"""FastAPI application factory.

Run in development with:  uvicorn app.main:app --reload
"""

from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app import __version__
from app.api.errors import install_error_handlers
from app.api.router import api_router
from app.config import get_settings

# A 10 MB photo plus the form's few text fields. A larger body is refused with 413 while
# it arrives, before any route (or the log-in check) runs, so one request cannot fill
# the server's memory or disk.
MAX_BODY_BYTES = 11 * 1024 * 1024
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
OWN_SITE = frozenset({"same-origin", "none"})  # values of the Sec-Fetch-Site header


async def refuse_cross_site_writes(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """CSRF. Browsers tell the server where a request comes from (`Sec-Fetch-Site`).
    A change of data is accepted only from the app's own pages. The SameSite=Lax cookie
    alone still lets a page on a sibling subdomain or another local port send one.
    Clients that send no such header (old browsers, scripts, tests) are not affected."""
    site = request.headers.get("sec-fetch-site")
    if request.method not in SAFE_METHODS and site is not None and site not in OWN_SITE:
        return JSONResponse(
            {"detail": "This request must come from the YourMove app itself."},
            status_code=403,
        )
    return await call_next(request)


def create_app() -> FastAPI:
    local = get_settings().is_local
    app = FastAPI(
        title="YourMove API",
        version=__version__,
        # Docs live under /v1 too, so the Vite dev proxy for /v1 also reaches them. Only on
        # a developer's PC: the docs page loads a script from a CDN at the app's address.
        docs_url="/v1/docs" if local else None,
        redoc_url=None,
        openapi_url="/v1/openapi.json" if local else None,
        max_body_size=MAX_BODY_BYTES,
        # The completion form has at most six fields and one photo.
        form_limits={"max_fields": 10, "max_files": 1},
    )
    app.middleware("http")(refuse_cross_site_writes)
    app.include_router(api_router)
    install_error_handlers(app)
    return app


app = create_app()
