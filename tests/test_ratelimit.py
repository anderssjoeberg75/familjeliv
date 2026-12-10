"""#2: inloggning och registrering hade ingen begränsning av antal försök, och varje försök kör
Argon2id med 64 MiB minne – lösenordsgissning och överbelastning var fritt fram."""
import threading
import time

import pytest

from app import crypto, ratelimit


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(ratelimit, "_clock", lambda: now[0])
    return now


def test_allow_blocks_after_limit_within_window(clock):
    assert [ratelimit.allow("k", 3, 60) for _ in range(4)] == [True, True, True, False]


def test_allow_resets_after_window(clock):
    for _ in range(3):
        ratelimit.allow("k", 3, 60)
    clock[0] += 61
    assert ratelimit.allow("k", 3, 60) is True


def test_keys_are_independent(clock):
    for _ in range(3):
        ratelimit.allow("a", 3, 60)
    assert ratelimit.allow("b", 3, 60) is True


def test_old_keys_are_pruned(clock, monkeypatch):
    monkeypatch.setattr(ratelimit, "MAX_KEYS", 10)
    for i in range(10):
        ratelimit.allow(f"k{i}", 3, 60)
    clock[0] += 61
    ratelimit.allow("ny", 3, 60)
    assert len(ratelimit._hits) <= 2


def login(client, email="johanna@example.com", password="fel-losen"):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_login_is_rate_limited_per_email(client, user):
    client.post("/api/auth/logout")
    codes = [login(client).status_code for _ in range(ratelimit.LOGIN_PER_EMAIL[0] + 1)]
    assert codes[:-1] == [401] * ratelimit.LOGIN_PER_EMAIL[0]
    assert codes[-1] == 429
    assert "För många försök" in login(client, password="hemligt123").json()["detail"]


def test_login_is_rate_limited_per_ip(client):
    n = ratelimit.LOGIN_PER_IP[0]
    codes = [login(client, email=f"x{i}@example.com").status_code for i in range(n + 1)]
    assert codes[-1] == 429 and 429 not in codes[:-1]


def test_register_is_rate_limited_per_ip(client):
    n = ratelimit.REGISTER_PER_IP[0]
    codes = [client.post("/api/auth/register", json={"name": "A", "email": f"a{i}@example.com", "password": "hemligt123",
                                                     "invite_code": "ABCD-EFGHJKMNPQ"}).status_code for i in range(n + 1)]
    assert codes[-1] == 429 and 429 not in codes[:-1]


def test_login_rejects_overlong_password(client):
    assert login(client, password="x" * 201).status_code == 422
    assert client.post("/api/auth/login", json={"email": "a" * 201, "password": "x"}).status_code == 422


def test_large_request_body_is_rejected(client):
    r = client.post("/api/auth/login", content=b"{" + b" " * (2 * 1024 * 1024) + b"}",
                    headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_argon2_runs_at_most_a_few_at_a_time(monkeypatch):
    running, peak, lock = [0], [0], threading.Lock()

    def slow(*a, **k):
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        time.sleep(0.02)
        with lock:
            running[0] -= 1
        return b"k" * 32
    monkeypatch.setattr(crypto, "hash_secret_raw", slow)
    threads = [threading.Thread(target=crypto.kek_from_secret, args=("s", b"salt" * 4)) for _ in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert 1 <= peak[0] <= crypto.ARGON2_AT_ONCE


def test_password_hashing_shares_the_limit(monkeypatch):
    from app import auth
    seen = []
    original = crypto.ARGON2_SLOTS

    class Spy:
        def __enter__(self):
            seen.append("in"); return original.__enter__()

        def __exit__(self, *exc):
            return original.__exit__(*exc)
    monkeypatch.setattr(crypto, "ARGON2_SLOTS", Spy())
    h = auth.hash_password("hemligt123")
    auth.verify_password(h, "hemligt123")
    assert seen == ["in", "in"]
