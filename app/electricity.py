"""Electricity spot price per price area from elprisetjustnu.se (SEK per kWh, excluding VAT;
since October 2025 one price per 15 minutes)."""
from datetime import datetime
from zoneinfo import ZoneInfo

from app.weather import round_half_away

TZ = ZoneInfo("Europe/Stockholm")
VAT = 1.25
AREAS = ("SE1", "SE2", "SE3", "SE4")


def now() -> datetime:
    return datetime.now(TZ)


def price_url(day: datetime, area: str) -> str:
    return f"https://www.elprisetjustnu.se/api/v1/prices/{day:%Y}/{day:%m-%d}_{area}.json"


class NoPrices(Exception):
    """The price service answered, but has no prices for the day (yet)."""


def _ore(sek: float) -> int:
    return round_half_away(sek * 100 * VAT)


def summarize_prices(entries: list[dict], at: datetime) -> dict:
    """Spot price in öre/kWh including VAT: now, the day's low and high, average per hour and the
    cheapest hour left today (the current hour included)."""
    if not entries:
        raise NoPrices()
    rows = [(datetime.fromisoformat(e["time_start"]), datetime.fromisoformat(e["time_end"]), e["SEK_per_kWh"])
            for e in entries]
    current = next((p for s, e, p in rows if s <= at < e), None)
    by_hour: dict[int, list[float]] = {}
    for s, _, p in rows:
        by_hour.setdefault(s.astimezone(TZ).hour, []).append(p)
    hours = [(_ore(sum(by_hour[h]) / len(by_hour[h])) if h in by_hour else None) for h in range(24)]
    later = [(hours[h], h) for h in range(at.astimezone(TZ).hour, 24) if hours[h] is not None]
    if not later:
        later = [(v, h) for h, v in enumerate(hours) if v is not None]
    cheapest, cheapest_h = min(later)
    prices = [p for _, _, p in rows]
    return {"now": _ore(current) if current is not None else None, "min": _ore(min(prices)), "max": _ore(max(prices)),
            "cheapest": cheapest, "cheapest_hour": f"{cheapest_h:02d}:00", "hours": hours}
