"""Which dates a (possibly repeating) calendar event falls on within a range."""
import calendar
from datetime import date, timedelta

REPEATS = ("none", "daily", "weekly", "biweekly", "monthly", "yearly")
MIN_GAP_DAYS = {"daily": 1, "weekly": 7, "biweekly": 14, "monthly": 28, "yearly": 365}


def max_span(repeat: str) -> int | None:
    """Largest allowed (end_date - date).days for a repeat, so that one occurrence ends before the
    next begins. None for a one-off event."""
    return None if repeat == "none" else MIN_GAP_DAYS[repeat] - 1


def _add_months(start: date, months: int) -> date | None:
    """None past the last representable date."""
    y, m = divmod(start.month - 1 + months, 12)
    year, month = start.year + y, m + 1
    if year > date.max.year:
        return None
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def occurrences(start: date, repeat: str, range_start: date, range_end: date,
                until: date | None = None, skipped: frozenset | set = frozenset()) -> list[date]:
    if repeat not in REPEATS:
        raise ValueError(f"Okänd upprepning: {repeat}")
    last = min(range_end, until) if until else range_end
    out: list[date] = []

    if repeat == "none":
        candidates = [start]
    elif repeat in ("daily", "weekly", "biweekly"):
        step = {"daily": 1, "weekly": 7, "biweekly": 14}[repeat]
        first = start
        if range_start > start:  # jump straight to the first occurrence in the range
            n = -(-(range_start - start).days // step)
            first = start + timedelta(days=n * step)
        candidates = []
        d = first
        while d <= last:
            candidates.append(d)
            if d > date.max - timedelta(days=step):
                break
            d += timedelta(days=step)
    else:
        months = 1 if repeat == "monthly" else 12
        n = max(0, (range_start.year - start.year) * 12 + range_start.month - start.month - months)
        n -= n % months
        candidates = []
        while True:
            d = _add_months(start, n)
            if d is None or d > last:
                break
            candidates.append(d)
            n += months

    for d in candidates:
        if range_start <= d <= last and d >= start and d not in skipped:
            out.append(d)
    return out
