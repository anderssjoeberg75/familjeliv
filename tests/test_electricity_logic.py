from datetime import datetime
from zoneinfo import ZoneInfo

from app.electricity import price_url, summarize_prices

TZ = ZoneInfo("Europe/Stockholm")


def quarter_prices(sek_by_hour):
    """elprisetjustnu.se format: one entry per 15 minutes, SEK per kWh excluding VAT."""
    out = []
    for h, sek in enumerate(sek_by_hour):
        for q in range(4):
            start = f"2026-12-10T{h:02d}:{q * 15:02d}:00+01:00"
            end_m = (q + 1) * 15
            end = f"2026-12-10T{h + (end_m == 60):02d}:{end_m % 60:02d}:00+01:00" if h < 23 or end_m < 60 \
                else "2026-12-11T00:00:00+01:00"
            out.append({"SEK_per_kWh": sek, "EUR_per_kWh": sek / 11, "EXR": 11.0,
                        "time_start": start, "time_end": end})
    return out


DAY = [1.0] * 24
DAY[3] = 0.4    # cheapest at night
DAY[18] = 2.4   # most expensive in the evening
DAY[22] = 0.6   # cheapest of the evening


def test_price_url():
    assert price_url(datetime(2026, 12, 10, 9, tzinfo=TZ), "SE3") == \
        "https://www.elprisetjustnu.se/api/v1/prices/2026/12-10_SE3.json"


def test_current_price_in_ore_including_vat():
    s = summarize_prices(quarter_prices(DAY), datetime(2026, 12, 10, 18, 20, tzinfo=TZ))
    assert s["now"] == 300  # 2.40 kr * 100 * 1.25


def test_min_and_max_of_the_day():
    s = summarize_prices(quarter_prices(DAY), datetime(2026, 12, 10, 9, tzinfo=TZ))
    assert (s["min"], s["max"]) == (50, 300)


def test_cheapest_remaining_hour():
    s = summarize_prices(quarter_prices(DAY), datetime(2026, 12, 10, 9, 5, tzinfo=TZ))
    assert s["cheapest_hour"] == "22:00" and s["cheapest"] == 75


def test_cheapest_includes_current_hour():
    s = summarize_prices(quarter_prices(DAY), datetime(2026, 12, 10, 3, 50, tzinfo=TZ))
    assert s["cheapest_hour"] == "03:00"


def test_hourly_prices_for_the_day():
    s = summarize_prices(quarter_prices(DAY), datetime(2026, 12, 10, 9, tzinfo=TZ))
    assert len(s["hours"]) == 24
    assert s["hours"][3] == 50 and s["hours"][18] == 300


def test_hourly_price_is_average_of_quarters():
    prices = quarter_prices(DAY)
    for i, sek in enumerate([0.8, 1.2, 1.0, 1.0]):
        prices[i]["SEK_per_kWh"] = sek
    s = summarize_prices(prices, datetime(2026, 12, 10, 0, 10, tzinfo=TZ))
    assert s["hours"][0] == 125
    assert s["now"] == 100  # the current quarter (00:00–00:15), not the hour average


def test_old_hourly_format_also_works():
    hourly = [{"SEK_per_kWh": sek, "time_start": f"2026-12-10T{h:02d}:00:00+01:00",
               "time_end": f"2026-12-10T{h:02d}:59:59+01:00"} for h, sek in enumerate(DAY)]
    s = summarize_prices(hourly, datetime(2026, 12, 10, 18, 30, tzinfo=TZ))
    assert s["now"] == 300


def test_ore_rounds_negative_prices_half_away_from_zero():
    """Bugg #9: int(x + 0.5) avrundade negativa priser fel (-2,0 öre blev -1)."""
    from app.electricity import _ore
    assert _ore(-0.016) == -2
    assert _ore(0.016) == 2
    assert _ore(-0.012) == -2   # -1,5 öre → -2
    assert _ore(0.0) == 0


def test_summarize_prices_empty_list_raises_no_prices():
    """Bugg #9: en tom prislista kraschade med ValueError från min()."""
    import pytest
    from app.electricity import NoPrices
    with pytest.raises(NoPrices):
        summarize_prices([], datetime(2026, 12, 10, 12, tzinfo=ZoneInfo("Europe/Stockholm")))
