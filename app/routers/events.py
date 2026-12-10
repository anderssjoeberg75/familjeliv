"""The family calendar: single, multi-day and repeating events, with skipped occurrences."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, model_validator

from app import crypto
from app.auth import current_user
from app.types import Text
from app.dates import OUT_OF_RANGE, in_range, parse_date
from app.recurrence import REPEATS, max_span, occurrences

router = APIRouter(prefix="/api/events")
TIME = r"^([01]\d|2[0-3]):[0-5]\d$"
MAX_SPAN_DAYS = 366


class EventIn(BaseModel):
    title: Text(200)
    date: date
    time: str | None = Field(default=None, pattern=TIME)
    end_date: date | None = None
    end_time: str | None = Field(default=None, pattern=TIME)
    place: str = Field(default="", max_length=200)
    who: str = Field(default="", max_length=80)
    repeat: str = "none"
    repeat_until: date | None = None

    @model_validator(mode="after")
    def check(self):
        if self.repeat not in REPEATS:
            raise ValueError("Okänd upprepning")
        if not all(in_range(d) for d in (self.date, self.end_date, self.repeat_until) if d):
            raise ValueError(OUT_OF_RANGE)
        if self.end_date and self.end_date < self.date:
            raise ValueError("Slutdatum före startdatum")
        if self.end_date == self.date:
            self.end_date = None
        span = (self.end_date - self.date).days if self.end_date else 0
        if span > MAX_SPAN_DAYS:
            raise ValueError("En händelse kan vara högst ett år lång")
        limit = max_span(self.repeat)
        if limit is not None and span > limit:
            raise ValueError("Ett återkommande tillfälle måste sluta innan nästa börjar")
        if self.time and self.end_time and not self.end_date and self.end_time <= self.time:
            raise ValueError("Sluttiden måste vara efter starttiden")
        if self.repeat == "none":
            self.repeat_until = None
        elif self.repeat_until and self.repeat_until < self.date:
            raise ValueError("Upprepningen kan inte sluta före första tillfället")
        return self


class SkipIn(BaseModel):
    date: date


def _row(db, eid: int, household_id: int):
    row = db.execute("SELECT * FROM events WHERE id = ? AND household_id = ?", (eid, household_id)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Händelsen finns inte")
    return row


ENCRYPTED = ("title", "place", "who")


def to_dict(row, dek: bytes) -> dict:
    d = dict(row)
    d.pop("household_id", None)
    d.pop("created_at", None)
    for k in ENCRYPTED:
        d[k] = crypto.dec(dek, d[k])
    return d


def _skips(db, eid: int) -> set[date]:
    return {date.fromisoformat(r["date"]) for r in db.execute(
        "SELECT date FROM event_skips WHERE event_id = ?", (eid,))}


@router.get("")
def list_events(start: str, end: str, request: Request, user=Depends(current_user)):
    s, e = parse_date(start), parse_date(end)
    if (e - s).days > 400:
        raise HTTPException(status_code=422, detail="För långt intervall")
    db = request.app.state.db
    rows = db.execute(
        "SELECT * FROM events WHERE household_id = ? AND date <= ? AND "
        "(repeat != 'none' AND (repeat_until IS NULL OR repeat_until >= ?) "
        " OR repeat = 'none' AND COALESCE(end_date, date) >= ?)",
        (user["household_id"], e.isoformat(), (s - timedelta(days=MAX_SPAN_DAYS)).isoformat(), s.isoformat())).fetchall()
    out, seen = [], set()
    for r in rows:
        first = date.fromisoformat(r["date"])
        span = (date.fromisoformat(r["end_date"]) - first).days if r["end_date"] else 0
        until = date.fromisoformat(r["repeat_until"]) if r["repeat_until"] else None
        event = to_dict(r, user["dek"])
        for occ in occurrences(first, r["repeat"], s - timedelta(days=span), e, until=until,
                               skipped=_skips(db, r["id"]) if r["repeat"] != "none" else set()):
            lo, hi = max(occ, s), min(occ + timedelta(days=span), e)
            for i in range((hi - lo).days + 1):  # only the days inside the range: linear time
                day = lo + timedelta(days=i)
                if (r["id"], day) not in seen:  # old overlapping series: once per day
                    seen.add((r["id"], day))
                    out.append({**event, "date": day.isoformat(), "start_date": occ.isoformat(),
                                "series_date": r["date"], "recurring": r["repeat"] != "none"})
    out.sort(key=lambda x: (x["date"], x["time"] is not None, x["time"] or "", x["id"]))
    return {"events": out}


def _values(data: EventIn, dek: bytes):
    return (crypto.enc(dek, data.title.strip()), data.date.isoformat(), data.time,
            data.end_date.isoformat() if data.end_date else None, data.end_time, crypto.enc(dek, data.place.strip()),
            crypto.enc(dek, data.who.strip()), data.repeat, data.repeat_until.isoformat() if data.repeat_until else None)


@router.post("", status_code=201)
def create_event(data: EventIn, request: Request, user=Depends(current_user)):
    db = request.app.state.db
    eid = db.execute(
        "INSERT INTO events (title, date, time, end_date, end_time, place, who, repeat, repeat_until, "
        "household_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (*_values(data, user["dek"]), user["household_id"])).lastrowid
    return to_dict(_row(db, eid, user["household_id"]), user["dek"])


@router.put("/{eid}")
def update_event(eid: int, data: EventIn, request: Request, user=Depends(current_user)):
    db = request.app.state.db
    values = _values(data, user["dek"])
    with db.transaction():
        old = _row(db, eid, user["household_id"])
        # A new rhythm (start, repeat or length) makes old skipped dates meaningless: they would hide
        # occurrences of the new series that nobody removed. Title, time, place, who and
        # repeat_until do not change which days the series falls on, so skips stay then.
        new = (data.date.isoformat(), data.repeat, data.end_date.isoformat() if data.end_date else None)
        if new != (old["date"], old["repeat"], old["end_date"]):
            db.execute("DELETE FROM event_skips WHERE event_id = ?", (eid,))
        db.execute("UPDATE events SET title = ?, date = ?, time = ?, end_date = ?, end_time = ?, place = ?, "
                   "who = ?, repeat = ?, repeat_until = ? WHERE id = ?", (*values, eid))
    return to_dict(_row(db, eid, user["household_id"]), user["dek"])


@router.post("/{eid}/skip", status_code=204)
def skip_occurrence(eid: int, data: SkipIn, request: Request, user=Depends(current_user)):
    """Remove one occurrence of a repeating event ("not this Thursday")."""
    db = request.app.state.db
    r = _row(db, eid, user["household_id"])
    until = date.fromisoformat(r["repeat_until"]) if r["repeat_until"] else None
    if r["repeat"] == "none" or not occurrences(date.fromisoformat(r["date"]), r["repeat"], data.date,
                                                data.date, until=until):
        raise HTTPException(status_code=422, detail="Händelsen inträffar inte det datumet")
    db.execute("INSERT OR IGNORE INTO event_skips (event_id, date) VALUES (?, ?)", (eid, data.date.isoformat()))
    return Response(status_code=204)


@router.delete("/{eid}", status_code=204)
def delete_event(eid: int, request: Request, user=Depends(current_user)):
    db = request.app.state.db
    _row(db, eid, user["household_id"])
    db.execute("DELETE FROM events WHERE id = ?", (eid,))
    return Response(status_code=204)
