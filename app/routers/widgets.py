"""Weather and electricity price for the dashboard, for the household's own place and price area."""
from fastapi import APIRouter, Depends, HTTPException, Request

from app import cache, electricity, external, weather
from app.auth import current_user
from app.routers.household import load_settings

router = APIRouter(prefix="/api/widgets")
WEATHER_TTL = 15 * 60
PRICE_TTL = 30 * 60


@router.get("/weather")
def get_weather(request: Request, user=Depends(current_user)):
    s = load_settings(request.app.state.db, user["household_id"], user["dek"])
    if "lat" not in s:
        return {"configured": False}
    params = weather.forecast_params(s["lat"], s["lon"])
    try:
        data = cache.get_or_load(("weather", params["latitude"], params["longitude"]), WEATHER_TTL,
                                 lambda: external.get_json(weather.FORECAST_URL, params))
    except external.ExternalError:
        raise HTTPException(status_code=502, detail="Vädret kunde inte hämtas just nu")
    return {"configured": True, **weather.summarize_forecast(data, s["city"])}


@router.get("/electricity")
def get_electricity(request: Request, user=Depends(current_user)):
    s = load_settings(request.app.state.db, user["household_id"], user["dek"])
    if not s.get("price_area"):
        return {"configured": False}
    at = electricity.now()
    url = electricity.price_url(at, s["price_area"])
    try:
        entries = cache.get_or_load(("price", url), PRICE_TTL, lambda: external.get_json(url))
    except external.ExternalError:
        raise HTTPException(status_code=502, detail="Elpriset kunde inte hämtas just nu")
    return {"configured": True, "area": s["price_area"], **electricity.summarize_prices(entries, at)}
