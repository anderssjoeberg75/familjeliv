"""Familjeliv – FastAPI app factory."""
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import crypto, db as database
from app.bodylimit import BodyLimit
from app.routers import auth as auth_routes, events, household, meals, notes, recipebank, recipes, shopping, widgets

STATIC = Path(__file__).resolve().parent.parent / "static"
DEFAULT_PORT = 8765  # not uvicorn's 8000, which other development servers often take


def server_options(env=os.environ) -> dict:
    """Where `python -m app` listens: FAMILJELIV_HOST (default 127.0.0.1) and FAMILJELIV_PORT."""
    raw = env.get("FAMILJELIV_PORT", str(DEFAULT_PORT))
    if not raw.isdigit() or not 1 <= int(raw) <= 65535:
        raise SystemExit(f"FAMILJELIV_PORT måste vara ett portnummer 1–65535, inte {raw!r}")
    return {"host": env.get("FAMILJELIV_HOST", "127.0.0.1"), "port": int(raw)}


MAX_BODY = 1024 * 1024  # bytes; nothing the app accepts is anywhere near this
CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; img-src 'self' data:; frame-ancestors 'none'")


def create_app(db_path: str | None = None, secure_cookies: bool | None = None) -> FastAPI:
    db_path = db_path or os.environ.get("FAMILJELIV_DB", "data/familjeliv.db")
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    # The API documentation lists every endpoint; it is off unless asked for (development).
    docs = os.environ.get("FAMILJELIV_API_DOCS", "0") == "1"
    app = FastAPI(title="Familjeliv", docs_url="/docs" if docs else None, redoc_url="/redoc" if docs else None,
                  openapi_url="/openapi.json" if docs else None)
    app.state.db = database.connect(db_path)
    if secure_cookies is None:  # Secure unless turned off (plain http on localhost while developing)
        secure_cookies = os.environ.get("FAMILJELIV_SECURE_COOKIES", "1") != "0"
    app.state.secure_cookies = secure_cookies

    app.include_router(auth_routes.router)
    app.include_router(household.router)
    app.include_router(recipes.router)
    app.include_router(recipebank.router)
    app.include_router(meals.router)
    app.include_router(shopping.router)
    app.include_router(events.router)
    app.include_router(notes.router)
    app.include_router(widgets.router)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        """Like FastAPI's default 422, but without echoing the client's input (passwords, huge fields)."""
        return JSONResponse({"detail": [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]}
                                        for e in exc.errors()]}, status_code=422)

    @app.exception_handler(crypto.Busy)
    async def busy(request, exc):
        return JSONResponse({"detail": "Servern är upptagen just nu. Försök igen om en stund."},
                            status_code=503, headers={"Retry-After": "10"})

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = CSP
        if secure_cookies:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    app.add_middleware(BodyLimit, max_bytes=MAX_BODY)  # outermost: counts bytes as they arrive

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/login", include_in_schema=False)
    def login_page():
        return FileResponse(STATIC / "login.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
