"""Familjeliv – FastAPI app factory."""
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import db as database
from app.routers import auth as auth_routes, events, meals, notes, recipes, shopping

STATIC = Path(__file__).resolve().parent.parent / "static"


def create_app(db_path: str | None = None, secure_cookies: bool | None = None) -> FastAPI:
    db_path = db_path or os.environ.get("FAMILJELIV_DB", "data/familjeliv.db")
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    app = FastAPI(title="Familjeliv")
    app.state.db = database.connect(db_path)
    if secure_cookies is None:
        secure_cookies = os.environ.get("FAMILJELIV_SECURE_COOKIES", "0") == "1"
    app.state.secure_cookies = secure_cookies

    app.include_router(auth_routes.router)
    app.include_router(recipes.router)
    app.include_router(meals.router)
    app.include_router(shopping.router)
    app.include_router(events.router)
    app.include_router(notes.router)
    return app
