"""The one place that calls outside services (weather, electricity price). Tests patch get_json."""
import httpx

TIMEOUT = 8.0
_transport = None  # tests put an httpx.MockTransport here


class ExternalError(Exception):
    pass


def get_json(url: str, params: dict | None = None):
    try:
        with httpx.Client(transport=_transport, timeout=TIMEOUT,
                          headers={"User-Agent": "Familjeliv/0.1"}) as client:
            r = client.get(url, params=params)
    except httpx.HTTPError as e:
        raise ExternalError(f"Ingen kontakt med {url}: {e}") from e
    try:
        body = r.json()
    except ValueError:
        body = None
    if isinstance(body, dict) and body.get("error"):
        raise ExternalError(str(body.get("reason") or "Fel från tjänsten"))
    if r.status_code != 200 or body is None:
        raise ExternalError(f"HTTP {r.status_code} från {url}")
    return body
