from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.auth import current_user
from app.dates import parse_date

router = APIRouter(prefix="/api/events")


class EventIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    date: str
    time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    who: str = Field(default="", max_length=80)


def to_dict(row) -> dict:
    d = dict(row)
    d.pop("household_id", None)
    return d


def _owned(db, eid: int, household_id: int):
    if not db.execute("SELECT 1 FROM events WHERE id = ? AND household_id = ?",
                      (eid, household_id)).fetchone():
        raise HTTPException(status_code=404, detail="Händelsen finns inte")


@router.get("")
def list_events(start: str, end: str, request: Request, user=Depends(current_user)):
    s, e = parse_date(start), parse_date(end)
    rows = request.app.state.db.execute(
        "SELECT * FROM events WHERE household_id = ? AND date BETWEEN ? AND ? "
        "ORDER BY date, time IS NOT NULL, time, id",
        (user["household_id"], s.isoformat(), e.isoformat())).fetchall()
    return {"events": [to_dict(r) for r in rows]}


@router.post("", status_code=201)
def create_event(data: EventIn, request: Request, user=Depends(current_user)):
    d = parse_date(data.date)
    db = request.app.state.db
    eid = db.execute(
        "INSERT INTO events (household_id, title, date, time, who) VALUES (?, ?, ?, ?, ?)",
        (user["household_id"], data.title.strip(), d.isoformat(), data.time, data.who.strip())).lastrowid
    return to_dict(db.execute("SELECT * FROM events WHERE id = ?", (eid,)).fetchone())


@router.put("/{eid}")
def update_event(eid: int, data: EventIn, request: Request, user=Depends(current_user)):
    d = parse_date(data.date)
    db = request.app.state.db
    _owned(db, eid, user["household_id"])
    db.execute("UPDATE events SET title = ?, date = ?, time = ?, who = ? WHERE id = ?",
               (data.title.strip(), d.isoformat(), data.time, data.who.strip(), eid))
    return to_dict(db.execute("SELECT * FROM events WHERE id = ?", (eid,)).fetchone())


@router.delete("/{eid}", status_code=204)
def delete_event(eid: int, request: Request, user=Depends(current_user)):
    db = request.app.state.db
    _owned(db, eid, user["household_id"])
    db.execute("DELETE FROM events WHERE id = ?", (eid,))
    return Response(status_code=204)
