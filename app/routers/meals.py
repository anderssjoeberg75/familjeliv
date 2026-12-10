from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.auth import current_user
from app.dates import current_iso_week, parse_date, week_days
from app.routers.recipes import get_owned

router = APIRouter(prefix="/api/meals")


class MealIn(BaseModel):
    title: str | None = Field(default=None, max_length=160)
    recipe_id: int | None = None


def week_meals(db, household_id: int, week: str) -> list[dict]:
    days = week_days(week)
    rows = db.execute(
        "SELECT m.date, m.title, m.recipe_id, r.name AS recipe_name, r.emoji "
        "FROM meals m LEFT JOIN recipes r ON r.id = m.recipe_id "
        "WHERE m.household_id = ? AND m.date BETWEEN ? AND ?",
        (household_id, days[0].isoformat(), days[-1].isoformat())).fetchall()
    by_date = {r["date"]: r for r in rows}
    out = []
    for d in days:
        r = by_date.get(d.isoformat())
        out.append({
            "date": d.isoformat(),
            "title": (r["title"] or r["recipe_name"]) if r else None,
            "recipe_id": r["recipe_id"] if r else None,
            "emoji": (r["emoji"] or "") if r else "",
        })
    return out


@router.get("")
def get_week(request: Request, week: str | None = None, user=Depends(current_user)):
    week = week or current_iso_week()
    return {"week": week, "days": week_meals(request.app.state.db, user["household_id"], week)}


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
        (user["household_id"], d.isoformat(), title, data.recipe_id))
    return {"date": d.isoformat(), "title": title, "recipe_id": data.recipe_id}


@router.delete("/{day}", status_code=204)
def clear_meal(day: str, request: Request, user=Depends(current_user)):
    d = parse_date(day)
    request.app.state.db.execute("DELETE FROM meals WHERE household_id = ? AND date = ?",
                                 (user["household_id"], d.isoformat()))
    return Response(status_code=204)
