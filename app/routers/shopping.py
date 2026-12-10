import json

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.auth import current_user
from app.dates import current_iso_week, week_days
from app.shopping_logic import categorize, split_quantity

router = APIRouter(prefix="/api/shopping")


class ItemIn(BaseModel):
    name: str = Field(max_length=500)


class ItemPatch(BaseModel):
    checked: bool | None = None
    name: str | None = Field(default=None, max_length=200)


def to_dict(row) -> dict:
    d = dict(row)
    d["checked"] = bool(d["checked"])
    d.pop("household_id", None)
    d.pop("source_key", None)
    return d


def insert_item(db, household_id: int, text: str, source: str = "", source_key: str | None = None):
    quantity, name = split_quantity(text)
    cur = db.execute(
        "INSERT OR IGNORE INTO shopping_items (household_id, name, quantity, category, source, source_key) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (household_id, name, quantity, categorize(name), source, source_key))
    if cur.rowcount == 0:
        return None
    return to_dict(db.execute("SELECT * FROM shopping_items WHERE id = ?", (cur.lastrowid,)).fetchone())


def _owned(db, iid: int, household_id: int):
    if not db.execute("SELECT 1 FROM shopping_items WHERE id = ? AND household_id = ?",
                      (iid, household_id)).fetchone():
        raise HTTPException(status_code=404, detail="Varan finns inte")


@router.get("")
def list_items(request: Request, user=Depends(current_user)):
    rows = request.app.state.db.execute(
        "SELECT * FROM shopping_items WHERE household_id = ? ORDER BY checked, category, id",
        (user["household_id"],)).fetchall()
    return {"items": [to_dict(r) for r in rows]}


@router.post("", status_code=201)
def add_items(data: ItemIn, request: Request, user=Depends(current_user)):
    parts = [p.strip() for p in data.name.split(",") if p.strip()]
    if not parts:
        raise HTTPException(status_code=422, detail="Skriv vad som ska handlas")
    db = request.app.state.db
    return {"items": [insert_item(db, user["household_id"], p) for p in parts]}


@router.post("/from-meals")
def add_from_meals(request: Request, week: str | None = None, user=Depends(current_user)):
    """Put the ingredients of the week's planned recipes on the list. Running it again adds nothing:
    each (day, recipe, ingredient) has a source_key."""
    days = week_days(week or current_iso_week())
    db = request.app.state.db
    rows = db.execute(
        "SELECT m.date, r.id, r.name, r.ingredients FROM meals m JOIN recipes r ON r.id = m.recipe_id "
        "WHERE m.household_id = ? AND m.date BETWEEN ? AND ? ORDER BY m.date",
        (user["household_id"], days[0].isoformat(), days[-1].isoformat())).fetchall()
    added = 0
    for r in rows:
        for i, ingredient in enumerate(json.loads(r["ingredients"])):
            key = f"meal:{r['date']}:{r['id']}:{i}"
            if insert_item(db, user["household_id"], ingredient, source=r["name"], source_key=key):
                added += 1
    return {"added": added}


@router.patch("/{iid}")
def update_item(iid: int, data: ItemPatch, request: Request, user=Depends(current_user)):
    db = request.app.state.db
    _owned(db, iid, user["household_id"])
    if data.checked is not None:
        db.execute("UPDATE shopping_items SET checked = ? WHERE id = ?", (int(data.checked), iid))
    if data.name and data.name.strip():
        quantity, name = split_quantity(data.name)
        db.execute("UPDATE shopping_items SET name = ?, quantity = ?, category = ? WHERE id = ?",
                   (name, quantity, categorize(name), iid))
    return to_dict(db.execute("SELECT * FROM shopping_items WHERE id = ?", (iid,)).fetchone())


@router.delete("/checked", status_code=204)
def clear_checked(request: Request, user=Depends(current_user)):
    request.app.state.db.execute("DELETE FROM shopping_items WHERE household_id = ? AND checked = 1",
                                 (user["household_id"],))
    return Response(status_code=204)


@router.delete("/{iid}", status_code=204)
def delete_item(iid: int, request: Request, user=Depends(current_user)):
    db = request.app.state.db
    _owned(db, iid, user["household_id"])
    db.execute("DELETE FROM shopping_items WHERE id = ?", (iid,))
    return Response(status_code=204)
