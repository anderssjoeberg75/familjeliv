import pytest

from app.weather import price_area_for, summarize_forecast, wmo_info

FORECAST = {
    "current": {"time": "2026-12-10T09:00", "temperature_2m": 1.4, "apparent_temperature": -2.6,
                "weather_code": 3, "wind_speed_10m": 3.36},
    "daily": {"time": ["2026-12-10", "2026-12-11", "2026-12-12", "2026-12-13"],
              "weather_code": [3, 71, 61, 0],
              "temperature_2m_max": [2.1, 0.6, 3.9, -1.2],
              "temperature_2m_min": [-1.3, -2.4, 0.2, -6.5]},
}


@pytest.mark.parametrize("code,text,icon", [
    (0, "Klart", "☀️"), (2, "Halvklart", "⛅"), (3, "Mulet", "☁️"), (45, "Dimma", "🌫️"),
    (61, "Regn", "🌧️"), (73, "Snöfall", "🌨️"), (95, "Åska", "⛈️"), (1234, "Växlande", "⛅"),
])
def test_wmo_info(code, text, icon):
    assert wmo_info(code) == (text, icon)


def test_summarize_current_weather():
    s = summarize_forecast(FORECAST, "Linköping")
    assert s["location"] == "Linköping"
    assert s["temp"] == 1 and s["feels_like"] == -3
    assert s["wind"] == 3.4
    assert (s["text"], s["icon"]) == ("Mulet", "☁️")


def test_summarize_next_three_days_skips_today():
    days = summarize_forecast(FORECAST, "Linköping")["days"]
    assert [d["date"] for d in days] == ["2026-12-11", "2026-12-12", "2026-12-13"]
    assert days[0] == {"date": "2026-12-11", "max": 1, "min": -2, "text": "Snöfall", "icon": "🌨️"}
    assert days[2]["min"] == -7  # rounds half away from zero, like a thermometer reading


@pytest.mark.parametrize("lat,area", [
    (65.58, "SE1"),   # Luleå
    (67.85, "SE1"),   # Kiruna
    (62.39, "SE2"),   # Sundsvall
    (63.18, "SE2"),   # Östersund
    (59.33, "SE3"),   # Stockholm
    (57.71, "SE3"),   # Göteborg
    (58.41, "SE3"),   # Linköping
    (55.60, "SE4"),   # Malmö
    (56.88, "SE4"),   # Växjö
])
def test_price_area_guess(lat, area):
    assert price_area_for(lat) == area
