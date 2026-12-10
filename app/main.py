"""Familjeliv – FastAPI app factory."""
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import db as database
from app.routers import auth as auth_routes, events, household, meals, notes, recipebank, recipes, shopping, widgets

STATIC = Path(__file__).resolve().parent.parent / "static"
MAX_BODY = 1024 * 1024  # bytes; nothing the app accepts is anywhere near this
CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; img-src 'self' data:; frame-ancestors 'none'")


def create_app(db_path: str | None = None, secure_cookies: bool | None = None) -> FastAPI:
    db_path = db_path or os.environ.get("FAMILJELIV_DB", "data/familjeliv.db")
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    app = FastAPI(title="Familjeliv")
    app.state.db = database.connect(db_path)
    if secure_cookies is None:
        secure_cookies = os.environ.get("FAMILJELIV_SECURE_COOKIES", "0") == "1"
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

    @app.middleware("http")
    async def security_headers(request, call_next):
        length = request.headers.get("content-length", "")
        if length.isdigit() and int(length) > MAX_BODY:
            response = JSONResponse({"detail": "För stor förfrågan"}, status_code=413)
        else:
            response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = CSP
        return response

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/login", include_in_schema=False)
    def login_page():
        return FileResponse(STATIC / "login.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
