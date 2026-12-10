"""A small in-memory cache with expiry, so the dashboard does not call outside services on every load."""
import threading
import time

_clock = time.monotonic
_lock = threading.Lock()
_store: dict = {}
MAX_ENTRIES = 500


def clear() -> None:
    with _lock:
        _store.clear()


def get_or_load(key, ttl_seconds: float, load):
    """Cached value for key, or load() (only a successful load is cached)."""
    now = _clock()
    with _lock:
        hit = _store.get(key)
        if hit and now - hit[0] < ttl_seconds:
            return hit[1]
    value = load()
    with _lock:
        if len(_store) >= MAX_ENTRIES:
            _store.clear()
        _store[key] = (now, value)
    return value
