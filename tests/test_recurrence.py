from datetime import date

import pytest

from app.recurrence import occurrences

D = date.fromisoformat


def occ(start, repeat, a, b, until=None, skipped=()):
    return [d.isoformat() for d in occurrences(D(start), repeat, D(a), D(b),
                                               until=D(until) if until else None,
                                               skipped={D(s) for s in skipped})]


def test_single_event_inside_range():
    assert occ("2026-12-10", "none", "2026-12-01", "2026-12-31") == ["2026-12-10"]


def test_single_event_outside_range():
    assert occ("2026-11-10", "none", "2026-12-01", "2026-12-31") == []


def test_weekly():
    assert occ("2026-11-26", "weekly", "2026-12-01", "2026-12-20") == ["2026-12-03", "2026-12-10", "2026-12-17"]


def test_biweekly_keeps_its_rhythm():
    assert occ("2026-11-26", "biweekly", "2026-12-01", "2026-12-31") == ["2026-12-10", "2026-12-24"]


def test_monthly_same_day_of_month():
    assert occ("2026-10-15", "monthly", "2026-11-01", "2027-01-31") == ["2026-11-15", "2026-12-15", "2027-01-15"]


def test_monthly_on_31st_falls_back_to_last_day():
    assert occ("2026-01-31", "monthly", "2026-02-01", "2026-04-30") == ["2026-02-28", "2026-03-31", "2026-04-30"]


def test_yearly_birthday():
    assert occ("2015-03-04", "yearly", "2026-01-01", "2026-12-31") == ["2026-03-04"]


def test_yearly_leap_day_uses_28_feb():
    assert occ("2020-02-29", "yearly", "2026-01-01", "2026-12-31") == ["2026-02-28"]


def test_daily():
    assert occ("2026-12-01", "daily", "2026-12-05", "2026-12-07") == ["2026-12-05", "2026-12-06", "2026-12-07"]


def test_never_before_start():
    assert occ("2026-12-10", "weekly", "2026-12-01", "2026-12-20") == ["2026-12-10", "2026-12-17"]


def test_until_is_inclusive():
    assert occ("2026-12-03", "weekly", "2026-12-01", "2026-12-31", until="2026-12-17") == [
        "2026-12-03", "2026-12-10", "2026-12-17"]


def test_skipped_dates_are_left_out():
    assert occ("2026-12-03", "weekly", "2026-12-01", "2026-12-31", skipped=["2026-12-24"]) == [
        "2026-12-03", "2026-12-10", "2026-12-17", "2026-12-31"]


def test_unknown_repeat_rejected():
    with pytest.raises(ValueError):
        occ("2026-12-03", "hourly", "2026-12-01", "2026-12-31")


def test_occurrences_stop_at_the_last_representable_date():
    """Bugg #8: d += timedelta passerade date.max och gav OverflowError."""
    from datetime import date
    from app.recurrence import occurrences
    assert occurrences(date(9999, 12, 30), "daily", date(9999, 12, 1), date(9999, 12, 31)) == \
        [date(9999, 12, 30), date(9999, 12, 31)]
    assert occurrences(date(9999, 12, 1), "weekly", date(9999, 12, 1), date(9999, 12, 31))[-1] == date(9999, 12, 29)
    assert occurrences(date(9999, 1, 31), "monthly", date(9999, 1, 1), date(9999, 12, 31))[-1] == date(9999, 12, 31)


@pytest.mark.parametrize("repeat,span", [("none", None), ("daily", 0), ("weekly", 6), ("biweekly", 13),
                                         ("monthly", 27), ("yearly", 364)])
def test_max_span_is_shorter_than_the_repeat_interval(repeat, span):
    """#15: ett återkommande tillfälle måste sluta innan nästa börjar."""
    from app.recurrence import max_span
    assert max_span(repeat) == span
