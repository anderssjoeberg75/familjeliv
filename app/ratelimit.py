"""Limits on attempts (login, register), counted in memory per key in a sliding window.

Behind a reverse proxy, start uvicorn with --proxy-headers --forwarded-allow-ips=<proxy>, so that
request.client.host is the visitor's address and not the proxy's."""
import threading
import time

_clock = time.monotonic
_lock = threading.Lock()
_hits: dict[str, list[float]] = {}
MAX_KEYS = 10_000

# (attempts, seconds)
LOGIN_PER_EMAIL = (5, 300)
LOGIN_PER_IP = (20, 60)
REGISTER_PER_IP = (10, 600)
TOO_MANY = "För många försök. Vänta en stund och försök igen."


def clear() -> None:
    with _lock:
        _hits.clear()


def allow(key: str, limit: int, window: float) -> bool:
    """True and counts the attempt, or False if key already has `limit` attempts in the window."""
    now = _clock()
    with _lock:
        if len(_hits) >= MAX_KEYS:  # forget keys with no recent attempts, so memory stays bounded
            for k in [k for k, v in _hits.items() if not v or now - v[-1] >= window]:
                del _hits[k]
        hits = [t for t in _hits.get(key, []) if now - t < window]
        if len(hits) >= limit:
            _hits[key] = hits
            return False
        hits.append(now)
        _hits[key] = hits
        return True
