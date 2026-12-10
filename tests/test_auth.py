def register(client, email="anna@example.com", password="hemligt123", name="Anna"):
    return client.post("/api/auth/register", json={
        "name": name, "email": email, "password": password, "household": "Familjen",
    })


def test_register_creates_user_and_logs_in(client):
    r = register(client)
    assert r.status_code == 201
    assert r.json()["user"]["name"] == "Anna"
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "anna@example.com"


def test_me_requires_login(client):
    assert client.get("/api/auth/me").status_code == 401


def test_register_rejects_duplicate_email(client):
    register(client)
    client.post("/api/auth/logout")
    assert register(client).status_code == 409


def test_register_rejects_short_password(client):
    assert register(client, password="kort").status_code == 422


def test_password_is_not_stored_in_plain_text(app, client):
    register(client)
    row = app.state.db.execute("SELECT password_hash FROM users").fetchone()
    assert "hemligt123" not in row["password_hash"]
    assert row["password_hash"].startswith("$argon2")


def test_login_with_correct_password(client):
    register(client)
    client.post("/api/auth/logout")
    r = client.post("/api/auth/login", json={"email": "anna@example.com", "password": "hemligt123"})
    assert r.status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_login_email_is_case_insensitive(client):
    register(client)
    client.post("/api/auth/logout")
    r = client.post("/api/auth/login", json={"email": "ANNA@Example.com", "password": "hemligt123"})
    assert r.status_code == 200


def test_login_with_wrong_password_fails(client):
    register(client)
    client.post("/api/auth/logout")
    r = client.post("/api/auth/login", json={"email": "anna@example.com", "password": "fel-losen"})
    assert r.status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_login_unknown_user_fails(client):
    r = client.post("/api/auth/login", json={"email": "ingen@example.com", "password": "hemligt123"})
    assert r.status_code == 401


def test_logout_ends_session(client):
    register(client)
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_session_cookie_is_httponly(client):
    r = register(client)
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie


def test_forged_session_token_is_rejected(client):
    client.cookies.set("fl_session", "forfalskad")
    assert client.get("/api/auth/me").status_code == 401


def test_household_member_can_be_added_and_log_in(client, user):
    r = client.post("/api/users", json={"name": "Tobbe", "email": "tobbe@example.com", "password": "tobbe1234"})
    assert r.status_code == 201
    names = [u["name"] for u in client.get("/api/users").json()["users"]]
    assert names == ["Johanna", "Tobbe"]
    client.post("/api/auth/logout")
    r = client.post("/api/auth/login", json={"email": "tobbe@example.com", "password": "tobbe1234"})
    assert r.json()["user"]["household_id"] == user["user"]["household_id"]


def test_users_list_requires_login(client):
    assert client.get("/api/users").status_code == 401


# ---- #4: sessioner, lösenordsbyte och utloggning överallt ------------------------------------
from fastapi.testclient import TestClient


def test_expired_sessions_are_deleted_on_login(app, client):
    """#4: utgångna sessioner (med inlåst hushållsnyckel) raderades aldrig."""
    register(client)
    app.state.db.execute("UPDATE sessions SET expires_at = '2000-01-01T00:00:00+00:00'")
    client.post("/api/auth/login", json={"email": "anna@example.com", "password": "hemligt123"})
    rows = app.state.db.execute("SELECT expires_at FROM sessions").fetchall()
    assert len(rows) == 1 and not rows[0]["expires_at"].startswith("2000")


def change_password(client, current="hemligt123", new="nyttlosen1"):
    return client.post("/api/auth/password", json={"current_password": current, "new_password": new})


def test_change_password_requires_current_password(client):
    register(client)
    assert change_password(client, current="fel-losen").status_code == 401


def test_change_password_requires_login(client):
    assert change_password(client).status_code == 401


def test_change_password_rejects_short_new_password(client):
    register(client)
    assert change_password(client, new="kort").status_code == 422


def test_change_password_then_login_with_new_password_reads_data(app, client):
    register(client)
    client.post("/api/shopping", json={"name": "Mjölk"})
    assert change_password(client).status_code == 204
    fresh = TestClient(app)
    assert fresh.post("/api/auth/login", json={"email": "anna@example.com", "password": "hemligt123"}).status_code == 401
    assert fresh.post("/api/auth/login", json={"email": "anna@example.com", "password": "nyttlosen1"}).status_code == 200
    assert [i["name"] for i in fresh.get("/api/shopping").json()["items"]] == ["Mjölk"]


def test_change_password_logs_out_other_sessions_but_keeps_this(app, client):
    register(client)
    other = TestClient(app)
    other.post("/api/auth/login", json={"email": "anna@example.com", "password": "hemligt123"})
    change_password(client)
    assert other.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me").status_code == 200


def test_logout_all_ends_every_session(app, client):
    register(client)
    other = TestClient(app)
    other.post("/api/auth/login", json={"email": "anna@example.com", "password": "hemligt123"})
    assert client.post("/api/auth/logout-all").status_code == 204
    assert other.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_logout_all_requires_login(client):
    assert client.post("/api/auth/logout-all").status_code == 401


def test_register_existing_email_does_not_name_the_reason(client):
    """#3: "E-postadressen används redan" avslöjade vilka adresser som har konto."""
    register(client)
    client.post("/api/auth/logout")
    r = register(client)
    assert "används" not in r.json()["detail"]
    assert "Logga in" in r.json()["detail"]


def test_register_existing_email_does_the_same_slow_work(client, monkeypatch):
    """#3: ett befintligt konto svarade utan någon Argon2-beräkning, alltså märkbart snabbare."""
    from app import auth as auth_module
    register(client)
    client.post("/api/auth/logout")
    calls = []
    original = auth_module.hash_password
    monkeypatch.setattr(auth_module, "hash_password", lambda p: calls.append(p) or original(p))
    register(client)
    assert calls == ["hemligt123"]
