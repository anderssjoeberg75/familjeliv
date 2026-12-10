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
