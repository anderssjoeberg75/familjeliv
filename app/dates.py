from datetime import date, timedelta

from fastapi import HTTPException


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise HTTPException(status_code=422, detail="Ogiltigt datum, använd ÅÅÅÅ-MM-DD")


def week_days(iso_week: str) -> list[date]:
    """'2026-W50' -> the seven dates of that ISO week, Monday first."""
    try:
        year, week = iso_week.split("-W")
        monday = date.fromisocalendar(int(year), int(week), 1)
    except ValueError:
        raise HTTPException(status_code=422, detail="Ogiltig vecka, använd ÅÅÅÅ-Wnn")
    return [monday + timedelta(days=i) for i in range(7)]


def current_iso_week(today: date | None = None) -> str:
    y, w, _ = (today or date.today()).isocalendar()
    return f"{y}-W{w:02d}"
