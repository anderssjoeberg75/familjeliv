"""Weather and electricity price on the dashboard. External APIs are mocked at the HTTP boundary
(app.external.get_json); the network is never used in tests."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app import cache, electricity, external
from tests.test_electricity_logic import DAY, quarter_prices
from tests.test_weather_logic import FORECAST

GEO = {"results": [{"name": "Linköping", "latitude": 58.41086, "longitude": 15.62157, "country_code": "SE",
                    "admin1": "Östergötlands län"}]}


@pytest.fixture
def fake_api(monkeypatch):
    calls = []
    responses = {"geocoding-api": GEO, "api.open-meteo": FORECAST, "elprisetjustnu": quarter_prices(DAY)}

    def get_json(url, params=None):
        calls.append((url, params or {}))
        for key, value in responses.items():
            if key in url:
                if isinstance(value, Exception):
                    raise value
                return value
        raise AssertionError(f"oväntat anrop {url}")

    monkeypatch.setattr(external, "get_json", get_json)
    monkeypatch.setattr(electricity, "now", lambda: datetime(2026, 12, 10, 18, 20, tzinfo=ZoneInfo("Europe/Stockholm")))
    cache.clear()
    return {"calls": calls, "responses": responses}


def set_city(client, city="Linköping", **extra):
    return client.put("/api/household/settings", json={"city": city, **extra})


def test_widgets_are_unconfigured_until_a_place_is_set(client, user, fake_api):
    assert client.get("/api/widgets/weather").json() == {"configured": False}
    assert client.get("/api/widgets/electricity").json() == {"configured": False}
    assert fake_api["calls"] == []


def test_setting_a_city_geocodes_it_and_suggests_price_area(client, user, fake_api):
    r = set_city(client, "linköping")
    assert r.status_code == 200
    assert r.json() == {"city": "Linköping", "region": "Östergötlands län", "price_area": "SE3"}
    assert client.get("/api/household").json()["settings"]["city"] == "Linköping"
    url, params = fake_api["calls"][0]
    assert params["name"] == "linköping" and params["countryCode"] == "SE"


def test_unknown_city_is_rejected(client, user, fake_api):
    fake_api["responses"]["geocoding-api"] = {}
    assert set_city(client, "Påhittköping").status_code == 422


def test_price_area_can_be_chosen(client, user, fake_api):
    r = set_city(client, price_area="SE4")
    assert r.json()["price_area"] == "SE4"


def test_invalid_price_area_rejected(client, user, fake_api):
    assert set_city(client, price_area="SE9").status_code == 422


def test_only_admin_changes_settings(client, user, fake_api):
    code = client.get("/api/household").json()["invite_code"]
    client.post("/api/auth/logout")
    client.post("/api/auth/register", json={"name": "T", "email": "t@example.com", "password": "hemligt123",
                                            "invite_code": code})
    assert set_city(client).status_code == 403


def test_place_is_stored_encrypted(app, client, user, fake_api):
    set_city(client)
    stored = "".join(str(v) for row in app.state.db.execute("SELECT * FROM households") for v in tuple(row))
    assert "Linköping" not in stored and "58.41" not in stored


def test_weather_for_the_household(client, user, fake_api):
    set_city(client)
    w = client.get("/api/widgets/weather").json()
    assert w["configured"] is True
    assert w["location"] == "Linköping" and w["temp"] == 1 and w["text"] == "Mulet"
    assert len(w["days"]) == 3
    url, params = fake_api["calls"][-1]
    assert "api.open-meteo.com" in url
    assert (params["latitude"], params["longitude"]) == (58.41, 15.62)  # rounded: ~1 km is plenty
    assert params["timezone"] == "Europe/Stockholm" and params["wind_speed_unit"] == "ms"


def test_weather_is_cached(client, user, fake_api):
    set_city(client)
    client.get("/api/widgets/weather")
    client.get("/api/widgets/weather")
    assert sum("/v1/forecast" in u for u, _ in fake_api["calls"]) == 1


def test_weather_upstream_failure_gives_502(client, user, fake_api):
    set_city(client)
    fake_api["responses"]["api.open-meteo"] = external.ExternalError("Daily API request limit exceeded")
    r = client.get("/api/widgets/weather")
    assert r.status_code == 502
    assert r.json()["detail"] == "Vädret kunde inte hämtas just nu"


def test_electricity_price_for_the_household(client, user, fake_api):
    set_city(client)
    e = client.get("/api/widgets/electricity").json()
    assert e["configured"] is True
    assert e["area"] == "SE3" and e["now"] == 300 and e["cheapest_hour"] == "22:00"
    assert any("12-10_SE3.json" in u for u, _ in fake_api["calls"])


def test_electricity_is_cached(client, user, fake_api):
    set_city(client)
    client.get("/api/widgets/electricity")
    client.get("/api/widgets/electricity")
    assert sum("elprisetjustnu" in u for u, _ in fake_api["calls"]) == 1


def test_electricity_upstream_failure_gives_502(client, user, fake_api):
    set_city(client)
    fake_api["responses"]["elprisetjustnu"] = external.ExternalError("404")
    assert client.get("/api/widgets/electricity").status_code == 502


def test_widgets_require_login(client):
    assert client.get("/api/widgets/weather").status_code == 401
    assert client.get("/api/widgets/electricity").status_code == 401


def test_electricity_empty_price_list_gives_502_and_is_not_cached(client, user, fake_api):
    """Bugg #9: en tom prislista cachades i 30 minuter och gav 500 vid varje sidladdning."""
    set_city(client)
    fake_api["responses"]["elprisetjustnu"] = []
    r = client.get("/api/widgets/electricity")
    assert r.status_code == 502
    assert "inte publicerat" in r.json()["detail"]
    fake_api["responses"]["elprisetjustnu"] = quarter_prices(DAY)
    assert client.get("/api/widgets/electricity").status_code == 200
