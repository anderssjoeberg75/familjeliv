"""Limits on attempts, counted in memory per key in a sliding window.

What is counted:
- login: every attempt per IP (LOGIN_PER_IP); only *failed* attempts per (email, IP) and per email
  (LOGIN_PER_EMAIL, LOGIN_FAILS_PER_EMAIL), so successful logins never lock anyone out and a stranger
  on another IP cannot lock out a member;
- register: every attempt per IP; password change and adding a member: every attempt per user.

Each key keeps its own window, so sweeping never shortens another rule's block. The table holds at
most MAX_KEYS keys: when it is full and nothing has expired, new keys are refused (fails closed).

Behind a reverse proxy, start uvicorn with --proxy-headers --forwarded-allow-ips=<proxy>, so that
request.client.host is the visitor's address and not the proxy's."""
import threading
import time

_clock = time.monotonic
_lock = threading.Lock()
_hits: dict[str, tuple[float, list[float]]] = {}  # key -> (window, timestamps)
_last_sweep = [float("-inf")]
MAX_KEYS = 10_000
SWEEP_EVERY = 1.0  # seconds; a full table is swept at most this often, so calls stay cheap

# (attempts, seconds)
LOGIN_PER_EMAIL = (5, 300)          # failed attempts per (email, IP)
LOGIN_FAILS_PER_EMAIL = (50, 3600)  # failed attempts per email, from anywhere
LOGIN_PER_IP = (20, 60)
REGISTER_PER_IP = (10, 600)
PASSWORD_CHANGE_PER_USER = (5, 900)
ADD_MEMBER_PER_USER = (10, 3600)
PASSWORD_FAILS_BEFORE_LOGOUT = 5    # wrong current passwords in a row → every session is ended
TOO_MANY = "För många försök. Vänta en stund och försök igen."


def clear() -> None:
    with _lock:
        _hits.clear()
        _last_sweep[0] = float("-inf")


def _recent(key: str, window: float, now: float) -> list[float]:
    entry = _hits.get(key)
    return [t for t in entry[1] if now - t < window] if entry else []


def _room_for(key: str, now: float) -> bool:
    """True if key may be stored. Call with the lock held."""
    if key in _hits or len(_hits) < MAX_KEYS:
        return True
    if now - _last_sweep[0] >= SWEEP_EVERY:
        _last_sweep[0] = now
        for k, (w, v) in list(_hits.items()):
            if not v or now - v[-1] >= w:
                del _hits[k]
    return len(_hits) < MAX_KEYS


def is_blocked(key: str, limit: int, window: float) -> bool:
    """True if key already has `limit` attempts in the window. Counts nothing."""
    with _lock:
        return len(_recent(key, window, _clock())) >= limit


def hit(key: str, window: float) -> int:
    """Counts one attempt and returns how many there are in the window (a full table: a huge number)."""
    now = _clock()
    with _lock:
        if not _room_for(key, now):
            return 1 << 30
        hits = _recent(key, window, now) + [now]
        _hits[key] = (window, hits)
        return len(hits)


def forget(key: str) -> None:
    with _lock:
        _hits.pop(key, None)


def allow(key: str, limit: int, window: float) -> bool:
    """True and counts the attempt, or False if key already has `limit` attempts in the window
    (or the table is full)."""
    now = _clock()
    with _lock:
        hits = _recent(key, window, now)
        if len(hits) >= limit or not _room_for(key, now):
            return False
        hits.append(now)
        _hits[key] = (window, hits)
        return True
