"""The household's own recipes. Private recipes are encrypted with the household key; a recipe
shared in the recipe bank is stored readable on purpose, since every user may read it."""
import json
from datetime import date, timedelta

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, StringConstraints

from app import crypto
from app.auth import current_user
from app.types import Text

router = APIRouter(prefix="/api/recipes")
FIELDS = ("name", "emoji", "ingredients", "instructions", "tags")
MAX_SHARED_PER_HOUSEHOLD = 200
Ingredient = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]


class RecipeIn(BaseModel):
    name: Text(120)
    emoji: str = Field(default="", max_length=8)
    ingredients: list[Ingredient] = Field(default_factory=list, max_length=100)
    instructions: str = Field(default="", max_length=10000)
    tags: list[Tag] = Field(default_factory=list, max_length=20)
    shared: bool = False


def _clean(items: list[str]) -> list[str]:
    return [i.strip() for i in items if i.strip()]


def stored_fields(values: dict, shared: bool, dek: bytes) -> tuple:
    """Column values for name, emoji, ingredients, instructions, tags."""
    if shared:
        return (values["name"], values["emoji"], json.dumps(values["ingredients"], ensure_ascii=False),
                values["instructions"], json.dumps(values["tags"], ensure_ascii=False))
    return (crypto.enc(dek, values["name"]), crypto.enc(dek, values["emoji"]), crypto.enc_json(dek, values["ingredients"]),
            crypto.enc(dek, values["instructions"]), crypto.enc_json(dek, values["tags"]))


def read_fields(row, dek: bytes | None) -> dict:
    if row["shared"]:
        return {"name": row["name"], "emoji": row["emoji"], "ingredients": json.loads(row["ingredients"]),
                "instructions": row["instructions"], "tags": json.loads(row["tags"])}
    return {"name": crypto.dec(dek, row["name"]), "emoji": crypto.dec(dek, row["emoji"]),
            "ingredients": crypto.dec_json(dek, row["ingredients"]),
            "instructions": crypto.dec(dek, row["instructions"]), "tags": crypto.dec_json(dek, row["tags"])}


def to_dict(row, dek: bytes | None) -> dict:
    return {"id": row["id"], **read_fields(row, dek), "shared": bool(row["shared"]), "source_id": row["source_id"]}


def get_owned(db, rid: int, household_id: int):
    row = db.execute("SELECT * FROM recipes WHERE id = ? AND household_id = ?", (rid, household_id)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Receptet finns inte")
    return row


def own_recipes(db, user) -> list[dict]:
    rows = db.execute("SELECT * FROM recipes WHERE household_id = ?", (user["household_id"],)).fetchall()
    return sorted((to_dict(r, user["dek"]) for r in rows), key=lambda r: r["name"].lower())


@router.get("")
def list_recipes(request: Request, q: str = "", user=Depends(current_user)):
    recipes = own_recipes(request.app.state.db, user)
    if q.strip():
        needle = q.strip().lower()
        recipes = [r for r in recipes
                   if needle in r["name"].lower() or any(needle in t.lower() for t in r["tags"])]
    return {"recipes": recipes}


@router.get("/suggestions")
def suggestions(request: Request, count: int = 5, tag: str = "", user=Depends(current_user)):
    """Dinner tips: the household's own recipes that have not been planned in the last three weeks
    (longest since last time first), then recipes from the shared recipe bank."""
    db = request.app.state.db
    since = (date.today() - timedelta(days=21)).isoformat()
    last = {r["recipe_id"]: r["last"] for r in db.execute(
        "SELECT recipe_id, MAX(date) AS last FROM meals WHERE household_id = ? AND recipe_id IS NOT NULL "
        "GROUP BY recipe_id", (user["household_id"],))}
    mine = own_recipes(db, user)
    own = [{**r, "source": "egna"} for r in mine if last.get(r["id"]) is None or last[r["id"]] < since]
    own.sort(key=lambda r: (last.get(r["id"]) is not None, last.get(r["id"]) or "", r["name"].lower()))
    names = {r["name"].lower() for r in mine}
    bank = db.execute("SELECT r.* FROM recipes r JOIN households h ON h.id = r.household_id "
                      "WHERE r.shared = 1 AND r.household_id != ? ORDER BY h.system DESC, r.name",
                      (user["household_id"],)).fetchall()
    tips = [{**to_dict(r, None), "source": "tips"} for r in bank if r["name"].lower() not in names]
    out = own + tips
    if tag.strip():
        out = [r for r in out if tag.strip().lower() in (t.lower() for t in r["tags"])]
    return {"suggestions": out[:max(1, min(count, 50))]}


def _values(data: RecipeIn) -> dict:
    return {"name": data.name.strip(), "emoji": data.emoji, "ingredients": _clean(data.ingredients),
            "instructions": data.instructions, "tags": _clean(data.tags)}


def _check_share_cap(db, household_id: int, except_id: int | None = None) -> None:
    """Shared recipes are downloaded by every user, so one household may share only so many.
    Call inside a transaction."""
    count = db.execute("SELECT COUNT(*) FROM recipes WHERE household_id = ? AND shared = 1 AND id != ?",
                       (household_id, except_id or 0)).fetchone()[0]
    if count >= MAX_SHARED_PER_HOUSEHOLD:
        raise HTTPException(status_code=422, detail=f"Ett hushåll kan dela högst {MAX_SHARED_PER_HOUSEHOLD} "
                                                    "recept i receptbanken")


@router.post("", status_code=201)
def create_recipe(data: RecipeIn, request: Request, user=Depends(current_user)):
    db = request.app.state.db
    with db.transaction():
        if data.shared:
            _check_share_cap(db, user["household_id"])
        rid = db.execute(
            "INSERT INTO recipes (household_id, name, emoji, ingredients, instructions, tags, shared, author_id, "
            "author_name) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user["household_id"], *stored_fields(_values(data), data.shared, user["dek"]), int(data.shared),
             user["id"], user["name"] if data.shared else None)).lastrowid
    return to_dict(get_owned(db, rid, user["household_id"]), user["dek"])


@router.get("/{rid}")
def get_recipe(rid: int, request: Request, user=Depends(current_user)):
    return to_dict(get_owned(request.app.state.db, rid, user["household_id"]), user["dek"])


@router.put("/{rid}")
def update_recipe(rid: int, data: RecipeIn, request: Request, user=Depends(current_user)):
    db = request.app.state.db
    with db.transaction():
        old = get_owned(db, rid, user["household_id"])
        if data.shared and not old["shared"]:
            _check_share_cap(db, user["household_id"], except_id=rid)
        # The bank shows who shared it; keep the original sharer, or name whoever shares it now.
        author = (old["author_name"] or user["name"]) if data.shared else None
        db.execute("UPDATE recipes SET name=?, emoji=?, ingredients=?, instructions=?, tags=?, shared=?, "
                   "author_name=? WHERE id=?",
                   (*stored_fields(_values(data), data.shared, user["dek"]), int(data.shared), author, rid))
    return to_dict(get_owned(db, rid, user["household_id"]), user["dek"])


@router.delete("/{rid}", status_code=204)
def delete_recipe(rid: int, request: Request, user=Depends(current_user)):
    """Planned dinners with the recipe stay, as plain titles with the recipe's name."""
    db = request.app.state.db
    name = read_fields(get_owned(db, rid, user["household_id"]), user["dek"])["name"]
    with db.transaction():
        db.execute("UPDATE meals SET title = ? WHERE household_id = ? AND recipe_id = ? AND title IS NULL",
                   (crypto.enc(user["dek"], name), user["household_id"], rid))
        db.execute("DELETE FROM recipes WHERE id = ?", (rid,))
    return Response(status_code=204)
