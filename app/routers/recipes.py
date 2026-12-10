import json

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from datetime import date, timedelta

from app.auth import current_user

router = APIRouter(prefix="/api/recipes")


class RecipeIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    emoji: str = Field(default="", max_length=8)
    ingredients: list[str] = Field(default_factory=list, max_length=100)
    instructions: str = Field(default="", max_length=10000)
    tags: list[str] = Field(default_factory=list, max_length=20)
    shared: bool = False


def to_dict(row) -> dict:
    d = dict(row)
    d["ingredients"] = json.loads(d["ingredients"])
    d["tags"] = json.loads(d["tags"])
    d["shared"] = bool(d.get("shared"))
    for k in ("household_id", "author_id", "created_at"):
        d.pop(k, None)
    return d


def _clean(items: list[str]) -> str:
    return json.dumps([i.strip() for i in items if i.strip()], ensure_ascii=False)


def get_owned(db, rid: int, household_id: int):
    row = db.execute("SELECT * FROM recipes WHERE id = ? AND household_id = ?",
                     (rid, household_id)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Receptet finns inte")
    return row


@router.get("")
def list_recipes(request: Request, q: str = "", user=Depends(current_user)):
    rows = request.app.state.db.execute(
        "SELECT * FROM recipes WHERE household_id = ? ORDER BY name COLLATE NOCASE",
        (user["household_id"],)).fetchall()
    recipes = [to_dict(r) for r in rows]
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
    rows = db.execute(
        "SELECT r.*, MAX(m.date) AS last_planned FROM recipes r "
        "LEFT JOIN meals m ON m.recipe_id = r.id AND m.household_id = r.household_id "
        "WHERE r.household_id = ? GROUP BY r.id "
        "HAVING last_planned IS NULL OR last_planned < ? "
        "ORDER BY last_planned IS NOT NULL, last_planned, r.name",
        (user["household_id"], since)).fetchall()
    own = []
    for r in rows:
        d = to_dict(r)
        d.pop("last_planned", None)
        own.append({**d, "source": "egna"})
    all_names = {r["name"].lower() for r in db.execute(
        "SELECT name FROM recipes WHERE household_id = ?", (user["household_id"],))}
    bank = db.execute("SELECT r.* FROM recipes r JOIN households h ON h.id = r.household_id "
                      "WHERE r.shared = 1 AND r.household_id != ? ORDER BY h.system DESC, r.name",
                      (user["household_id"],)).fetchall()
    tips = [{**to_dict(r), "source": "tips"} for r in bank if r["name"].lower() not in all_names]
    out = own + tips
    if tag.strip():
        out = [r for r in out if tag.strip().lower() in (t.lower() for t in r["tags"])]
    return {"suggestions": out[:max(1, min(count, 50))]}


@router.post("", status_code=201)
def create_recipe(data: RecipeIn, request: Request, user=Depends(current_user)):
    db = request.app.state.db
    rid = db.execute(
        "INSERT INTO recipes (household_id, name, emoji, ingredients, instructions, tags, shared, author_id) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (user["household_id"], data.name.strip(), data.emoji, _clean(data.ingredients),
         data.instructions, _clean(data.tags), int(data.shared), user["id"])).lastrowid
    return to_dict(get_owned(db, rid, user["household_id"]))


@router.get("/{rid}")
def get_recipe(rid: int, request: Request, user=Depends(current_user)):
    return to_dict(get_owned(request.app.state.db, rid, user["household_id"]))


@router.put("/{rid}")
def update_recipe(rid: int, data: RecipeIn, request: Request, user=Depends(current_user)):
    db = request.app.state.db
    get_owned(db, rid, user["household_id"])
    db.execute("UPDATE recipes SET name=?, emoji=?, ingredients=?, instructions=?, tags=?, shared=? WHERE id=?",
               (data.name.strip(), data.emoji, _clean(data.ingredients), data.instructions,
                _clean(data.tags), int(data.shared), rid))
    return to_dict(get_owned(db, rid, user["household_id"]))


@router.delete("/{rid}", status_code=204)
def delete_recipe(rid: int, request: Request, user=Depends(current_user)):
    db = request.app.state.db
    get_owned(db, rid, user["household_id"])
    db.execute("DELETE FROM recipes WHERE id = ?", (rid,))
    return Response(status_code=204)
