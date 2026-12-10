"""Weather from Open-Meteo (same source as HealthChat's weather card) and place lookups."""
import math

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"


def round_half_away(x: float) -> int:
    return int(math.copysign(math.floor(abs(x) + 0.5), x))


def wmo_info(code: int) -> tuple[str, str]:
    """Swedish description and emoji for a WMO weather code."""
    c = int(code)
    table = [
        ((0,), "Klart", "☀️"), ((1,), "Mestadels klart", "🌤️"), ((2,), "Halvklart", "⛅"),
        ((3,), "Mulet", "☁️"), ((45, 48), "Dimma", "🌫️"), ((51, 53, 55, 56, 57), "Duggregn", "🌦️"),
        ((61, 63, 65, 66, 67), "Regn", "🌧️"), ((71, 73, 75, 77), "Snöfall", "🌨️"),
        ((80, 81, 82), "Regnskurar", "🌦️"), ((85, 86), "Snöbyar", "🌨️"), ((95, 96, 99), "Åska", "⛈️"),
    ]
    for codes, text, icon in table:
        if c in codes:
            return text, icon
    return "Växlande", "⛅"


def forecast_params(lat: float, lon: float) -> dict:
    return {"latitude": round(lat, 2), "longitude": round(lon, 2),
            "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min",
            "timezone": "Europe/Stockholm", "wind_speed_unit": "ms", "forecast_days": 4}


def summarize_forecast(data: dict, location: str) -> dict:
    cur = data["current"]
    text, icon = wmo_info(cur["weather_code"])
    daily = data["daily"]
    days = []
    for i in range(1, min(4, len(daily["time"]))):
        d_text, d_icon = wmo_info(daily["weather_code"][i])
        days.append({"date": daily["time"][i], "max": round_half_away(daily["temperature_2m_max"][i]),
                     "min": round_half_away(daily["temperature_2m_min"][i]), "text": d_text, "icon": d_icon})
    return {"location": location, "temp": round_half_away(cur["temperature_2m"]),
            "feels_like": round_half_away(cur["apparent_temperature"]),
            "wind": round(cur["wind_speed_10m"], 1), "text": text, "icon": icon, "days": days}


def geocode_params(name: str) -> dict:
    return {"name": name, "count": 1, "language": "sv", "countryCode": "SE"}


def price_area_for(lat: float) -> str:
    """A first guess at the electricity price area from latitude. The borders follow regions, not
    latitudes, so the household can change it."""
    if lat >= 65.5:
        return "SE1"
    if lat >= 61.5:
        return "SE2"
    if lat >= 57.2:
        return "SE3"
    return "SE4"
