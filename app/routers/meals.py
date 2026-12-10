from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import crypto
from app.auth import current_user
from app.dates import current_iso_week, parse_date, week_days
from app.routers.recipes import get_owned, read_fields

router = APIRouter(prefix="/api/meals")


class MealIn(BaseModel):
    title: str | None = Field(default=None, max_length=160)
    recipe_id: int | None = None


def week_meals(db, household_id: int, week: str, dek: bytes) -> list[dict]:
    days = week_days(week)
    rows = db.execute("SELECT date, title, recipe_id FROM meals WHERE household_id = ? AND date BETWEEN ? AND ?",
                      (household_id, days[0].isoformat(), days[-1].isoformat())).fetchall()
    by_date = {r["date"]: r for r in rows}
    recipes = {}
    for r in rows:
        if r["recipe_id"] and r["recipe_id"] not in recipes:
            recipes[r["recipe_id"]] = read_fields(get_owned(db, r["recipe_id"], household_id), dek)
    out = []
    for d in days:
        r = by_date.get(d.isoformat())
        recipe = recipes.get(r["recipe_id"]) if r else None
        title = crypto.dec(dek, r["title"]) if r else None
        out.append({
            "date": d.isoformat(),
            "title": title or (recipe["name"] if recipe else None),
            "recipe_id": r["recipe_id"] if r else None,
            "emoji": (recipe["emoji"] if recipe else "") or "",
        })
    return out


@router.get("")
def get_week(request: Request, week: str | None = None, user=Depends(current_user)):
    week = week or current_iso_week()
    return {"week": week, "days": week_meals(request.app.state.db, user["household_id"], week, user["dek"])}


@router.put("/{day}")
def set_meal(day: str, data: MealIn, request: Request, user=Depends(current_user)):
    d = parse_date(day)
    db = request.app.state.db
    title = (data.title or "").strip() or None
    if title is None and data.recipe_id is None:
        raise HTTPException(status_code=422, detail="Ange en rätt eller välj ett recept")
    if data.recipe_id is not None:
        get_owned(db, data.recipe_id, user["household_id"])
    db.execute(
        "INSERT INTO meals (household_id, date, title, recipe_id) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (household_id, date) DO UPDATE SET title = excluded.title, "
        "recipe_id = excluded.recipe_id",
        (user["household_id"], d.isoformat(), crypto.enc(user["dek"], title), data.recipe_id))
    return {"date": d.isoformat(), "title": title, "recipe_id": data.recipe_id}


@router.delete("/{day}", status_code=204)
def clear_meal(day: str, request: Request, user=Depends(current_user)):
    d = parse_date(day)
    request.app.state.db.execute("DELETE FROM meals WHERE household_id = ? AND date = ?",
                                 (user["household_id"], d.isoformat()))
    return Response(status_code=204)
