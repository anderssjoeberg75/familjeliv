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

    class Spy:  # #18: slots are taken with acquire(timeout=...) so the wait is bounded
        def acquire(self, timeout=None):
            seen.append("in"); return original.acquire(timeout=timeout)

        def release(self):
            original.release()
    monkeypatch.setattr(crypto, "ARGON2_SLOTS", Spy())
    h = auth.hash_password("hemligt123")
    auth.verify_password(h, "hemligt123")
    assert seen == ["in", "in"]


# --- #17: rensning med fel fönster, obegränsat minne och utelåsning av medlemmar ---

def test_email_block_survives_sweep_by_shorter_window(clock, monkeypatch):
    """#17: ett anrop med 60 s-fönster rensade bort en 300 s-spärr när tabellen var full."""
    monkeypatch.setattr(ratelimit, "MAX_KEYS", 100)
    for _ in range(5):
        ratelimit.allow("login-email:victim", 5, 300)
    for i in range(100):
        ratelimit.allow(f"login-email:junk{i}", 5, 300)
    clock[0] += 61
    ratelimit.allow("login-ip:1.2.3.4", 20, 60)
    assert ratelimit.allow("login-email:victim", 5, 300) is False


def test_table_never_grows_past_max_keys(clock, monkeypatch):
    """#17: rensningen tog bara gamla nycklar, så tabellen växte förbi MAX_KEYS utan gräns."""
    monkeypatch.setattr(ratelimit, "MAX_KEYS", 100)
    for i in range(1000):
        ratelimit.allow(f"login-email:x{i}", 5, 300)
    assert len(ratelimit._hits) <= 100


def test_is_blocked_does_not_count_and_hit_counts(clock):
    assert ratelimit.is_blocked("k", 2, 60) is False
    assert ratelimit.is_blocked("k", 2, 60) is False
    assert ratelimit.hit("k", 60) == 1
    assert ratelimit.hit("k", 60) == 2
    assert ratelimit.is_blocked("k", 2, 60) is True
    ratelimit.forget("k")
    assert ratelimit.is_blocked("k", 2, 60) is False


@pytest.fixture
def ip(monkeypatch):
    from app.routers import auth as auth_routes
    current = ["10.0.0.1"]
    monkeypatch.setattr(auth_routes, "_client_ip", lambda request: current[0])
    return current


def test_ip_blocked_request_creates_no_email_key(client, ip):
    """#17: varje kontroll räknades även när IP-spärren redan slagit till – billiga nya nycklar."""
    for i in range(ratelimit.LOGIN_PER_IP[0]):
        login(client, email=f"x{i}@example.com")
    before = len(ratelimit._hits)
    assert login(client, email="ny@example.com").status_code == 429
    assert len(ratelimit._hits) == before


def test_successful_logins_are_not_counted(client, user, ip):
    """#17: lyckade inloggningar räknades, så en familj med många enheter kunde låsa sig själv."""
    client.post("/api/auth/logout")
    codes = [login(client, password="hemligt123").status_code for _ in range(ratelimit.LOGIN_PER_EMAIL[0] + 2)]
    assert codes == [200] * len(codes)


def test_stranger_cannot_lock_out_member_on_another_ip(client, user, ip):
    """#17: en främling som känner till e-posten kunde hålla en medlem utelåst."""
    client.post("/api/auth/logout")
    ip[0] = "203.0.113.9"
    for _ in range(ratelimit.LOGIN_PER_EMAIL[0] + 1):
        login(client)
    assert login(client).status_code == 429
    ip[0] = "10.0.0.2"
    assert login(client, password="hemligt123").status_code == 200


def test_distributed_guessing_is_still_stopped(client, user, ip, monkeypatch):
    """#17: en global gräns per e-post stoppar gissning från många IP-adresser."""
    client.post("/api/auth/logout")
    monkeypatch.setattr(ratelimit, "LOGIN_FAILS_PER_EMAIL", (8, 3600))
    n = 8
    for i in range(n):
        ip[0] = f"198.51.100.{i % 250}"
        assert login(client).status_code == 401
    ip[0] = "192.0.2.1"
    assert login(client).status_code == 429


# --- #18: lösenordsbyte och "lägg till medlem" saknade försöksgräns ---

def change(client, current, new="nyttlosen1"):
    return client.post("/api/auth/password", json={"current_password": current, "new_password": new})


def test_password_change_is_rate_limited_per_user(client, user):
    """#18: lösenordsbyte kunde provas obegränsat (Argon2 varje gång)."""
    pw = ["hemligt123", "nyttlosen1"]
    n = ratelimit.PASSWORD_CHANGE_PER_USER[0]
    codes = [change(client, pw[i % 2], pw[(i + 1) % 2]).status_code for i in range(n + 1)]
    assert codes == [204] * n + [429]


def test_repeated_wrong_current_password_logs_out_everywhere(client, user):
    """#18: med en stulen session kunde medlemmens riktiga lösenord gissas fram obegränsat."""
    codes = [change(client, f"fel{i}xxxxx").status_code for i in range(ratelimit.PASSWORD_FAILS_BEFORE_LOGOUT)]
    assert codes == [401] * len(codes)
    assert client.get("/api/auth/me").status_code == 401


def test_a_correct_change_resets_the_failure_count(client, user):
    for i in range(ratelimit.PASSWORD_FAILS_BEFORE_LOGOUT - 1):
        change(client, f"fel{i}xxxxx")
    assert change(client, "hemligt123").status_code == 204
    change(client, "felxxxxxxx")
    assert client.get("/api/auth/me").status_code == 200


def test_add_member_is_rate_limited_per_admin(client, user):
    """#18: "lägg till medlem" kör Argon2 två gånger per anrop utan gräns."""
    n = ratelimit.ADD_MEMBER_PER_USER[0]
    codes = [client.post("/api/users", json={"name": "B", "email": f"b{i}@example.com",
                                             "password": "hemligt123"}).status_code for i in range(n + 1)]
    assert codes == [201] * n + [429]


def test_add_member_with_taken_email_skips_argon2(client, user, monkeypatch):
    """#18: upptagen e-post upptäcktes först efter två Argon2-beräkningar."""
    from app import auth
    def boom(*a, **k):
        raise AssertionError("Argon2 ska inte köras för en upptagen e-post")
    monkeypatch.setattr(auth, "hash_password", boom)
    monkeypatch.setattr(crypto, "kek_from_secret", boom)
    r = client.post("/api/users", json={"name": "B", "email": "johanna@example.com", "password": "hemligt123"})
    assert r.status_code == 409


def test_argon2_wait_is_bounded_and_answers_503(client, user, monkeypatch):
    """#18: en väntande Argon2-förfrågan blockerade en tråd obegränsat; nu 503 efter en stund."""
    monkeypatch.setattr(crypto, "ARGON2_SLOTS", threading.BoundedSemaphore(1))
    monkeypatch.setattr(crypto, "ARGON2_WAIT", 0.05)
    crypto.ARGON2_SLOTS.acquire()
    try:
        client.post("/api/auth/logout")
        r = client.post("/api/auth/login", json={"email": "johanna@example.com", "password": "hemligt123"})
    finally:
        crypto.ARGON2_SLOTS.release()
    assert r.status_code == 503
    assert "upptagen" in r.json()["detail"]
