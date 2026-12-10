"""The shopping list. Item name, quantity, store section and source are encrypted with the
household key, so sorting happens after decryption."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import crypto
from app.auth import current_user
from app.dates import current_iso_week, week_days
from app.routers.recipes import read_fields
from app.shopping_logic import categorize, ingredient_key, split_items, split_quantity

router = APIRouter(prefix="/api/shopping")


class ItemIn(BaseModel):
    name: str = Field(max_length=500)


class ItemPatch(BaseModel):
    checked: bool | None = None
    name: str | None = Field(default=None, max_length=200)


def to_dict(row, dek: bytes) -> dict:
    return {"id": row["id"], "name": crypto.dec(dek, row["name"]), "quantity": crypto.dec(dek, row["quantity"]),
            "category": crypto.dec(dek, row["category"]), "checked": bool(row["checked"]),
            "source": crypto.dec(dek, row["source"]), "created_at": row["created_at"]}


def insert_item(db, user, text: str, source: str = "", source_key: str | None = None):
    """A new item, or None if one with this source_key has been added before – also when that item
    has since been bought and cleared away (shopping_added_keys remembers it)."""
    dek = user["dek"]
    quantity, name = split_quantity(text)
    values = (user["household_id"], crypto.enc(dek, name), crypto.enc(dek, quantity),
              crypto.enc(dek, categorize(name)), crypto.enc(dek, source), source_key)
    with db.transaction():
        if source_key is not None and db.execute(
                "INSERT OR IGNORE INTO shopping_added_keys (household_id, source_key) VALUES (?, ?)",
                (user["household_id"], source_key)).rowcount == 0:
            return None
        cur = db.execute(
            "INSERT INTO shopping_items (household_id, name, quantity, category, source, source_key) "
            "VALUES (?, ?, ?, ?, ?, ?)", values)
    return to_dict(db.execute("SELECT * FROM shopping_items WHERE id = ?", (cur.lastrowid,)).fetchone(), dek)


def _owned(db, iid: int, household_id: int):
    if not db.execute("SELECT 1 FROM shopping_items WHERE id = ? AND household_id = ?",
                      (iid, household_id)).fetchone():
        raise HTTPException(status_code=404, detail="Varan finns inte")


@router.get("")
def list_items(request: Request, user=Depends(current_user)):
    rows = request.app.state.db.execute("SELECT * FROM shopping_items WHERE household_id = ?",
                                        (user["household_id"],)).fetchall()
    items = [to_dict(r, user["dek"]) for r in rows]
    items.sort(key=lambda i: (i["checked"], i["category"], i["id"]))
    return {"items": items}


@router.post("", status_code=201)
def add_items(data: ItemIn, request: Request, user=Depends(current_user)):
    parts = split_items(data.name)
    if not parts:
        raise HTTPException(status_code=422, detail="Skriv vad som ska handlas")
    return {"items": [insert_item(request.app.state.db, user, p) for p in parts]}


@router.post("/from-meals")
def add_from_meals(request: Request, week: str | None = None, user=Depends(current_user)):
    """Put the ingredients of the week's planned recipes on the list. Running it again adds nothing,
    not even after the items were bought and cleared: each (day, recipe, ingredient text) has a
    source_key (shopping_logic.ingredient_key)."""
    days = week_days(week or current_iso_week())
    db = request.app.state.db
    rows = db.execute(
        "SELECT m.date, r.* FROM meals m JOIN recipes r ON r.id = m.recipe_id "
        "WHERE m.household_id = ? AND m.date BETWEEN ? AND ? ORDER BY m.date",
        (user["household_id"], days[0].isoformat(), days[-1].isoformat())).fetchall()
    added = 0
    for r in rows:
        recipe = read_fields(r, user["dek"])
        _convert_position_keys(db, user, r["date"], r["id"], recipe["ingredients"])
        for ingredient in recipe["ingredients"]:
            key = ingredient_key(user["dek"], r["date"], r["id"], ingredient)
            if insert_item(db, user, ingredient, source=recipe["name"], source_key=key):
                added += 1
    return {"added": added}


def _convert_position_keys(db, user, day: str, recipe_id: int, ingredients: list[str]) -> None:
    """Keys from before #20 held the ingredient's position ("meal:{day}:{recipe}:{index}"). Turn them
    into text keys once, read against the recipe as it is now, so upgrading adds no duplicates."""
    hid, prefix = user["household_id"], f"meal:{day}:{recipe_id}:"
    old = {r["source_key"] for r in db.execute(
        "SELECT source_key FROM shopping_added_keys WHERE household_id = ? AND substr(source_key, 1, ?) = ?",
        (hid, len(prefix), prefix))}
    if not old:
        return
    with db.transaction():
        for i, ingredient in enumerate(ingredients):
            if prefix + str(i) in old:
                db.execute("INSERT OR IGNORE INTO shopping_added_keys (household_id, source_key) VALUES (?, ?)",
                           (hid, ingredient_key(user["dek"], day, recipe_id, ingredient)))
        db.execute("DELETE FROM shopping_added_keys WHERE household_id = ? AND substr(source_key, 1, ?) = ?",
                   (hid, len(prefix), prefix))


@router.patch("/{iid}")
def update_item(iid: int, data: ItemPatch, request: Request, user=Depends(current_user)):
    db, dek = request.app.state.db, user["dek"]
    _owned(db, iid, user["household_id"])
    if data.checked is not None:
        db.execute("UPDATE shopping_items SET checked = ? WHERE id = ?", (int(data.checked), iid))
    if data.name and data.name.strip():
        quantity, name = split_quantity(data.name)
        db.execute("UPDATE shopping_items SET name = ?, quantity = ?, category = ? WHERE id = ?",
                   (crypto.enc(dek, name), crypto.enc(dek, quantity), crypto.enc(dek, categorize(name)), iid))
    return to_dict(db.execute("SELECT * FROM shopping_items WHERE id = ?", (iid,)).fetchone(), dek)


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
