from datetime import date, timedelta

from fastapi import HTTPException

# Dates the app accepts. Far outside these, date arithmetic overflows (year 1 and 9999).
MIN_DATE, MAX_DATE = date(1900, 1, 1), date(2200, 12, 31)
OUT_OF_RANGE = "Datumet ligger utanför tillåtet intervall (1900–2200)"


def in_range(d: date) -> bool:
    return MIN_DATE <= d <= MAX_DATE


def parse_date(value: str) -> date:
    try:
        d = date.fromisoformat(value)
    except ValueError:
        raise HTTPException(status_code=422, detail="Ogiltigt datum, använd ÅÅÅÅ-MM-DD")
    if not in_range(d):
        raise HTTPException(status_code=422, detail=OUT_OF_RANGE)
    return d


def week_days(iso_week: str) -> list[date]:
    """'2026-W50' -> the seven dates of that ISO week, Monday first."""
    try:
        year, week = iso_week.split("-W")
        monday = date.fromisocalendar(int(year), int(week), 1)
    except ValueError:
        raise HTTPException(status_code=422, detail="Ogiltig vecka, använd ÅÅÅÅ-Wnn")
    if not (in_range(monday) and in_range(monday + timedelta(days=6))):
        raise HTTPException(status_code=422, detail=OUT_OF_RANGE)
    return [monday + timedelta(days=i) for i in range(7)]


def current_iso_week(today: date | None = None) -> str:
    y, w, _ = (today or date.today()).isocalendar()
    return f"{y}-W{w:02d}"
