"""#5: härdning för produktion – Secure-cookie som standard, HSTS, ingen öppen API-dokumentation
och __Host--prefix på sessionscookien."""
import pytest
from fastapi.testclient import TestClient

from app.main import create_app

NEW = {"name": "Anna", "email": "anna@example.com", "password": "hemligt123"}


@pytest.fixture
def make_app(tmp_path, monkeypatch):
    apps = []

    def make(**kw):
        a = create_app(db_path=str(tmp_path / f"h{len(apps)}.db"), **kw)
        apps.append(a)
        return a
    yield make
    for a in apps:
        a.state.db.close()


def test_session_cookie_is_secure_by_default(make_app, monkeypatch):
    monkeypatch.delenv("FAMILJELIV_SECURE_COOKIES", raising=False)
    client = TestClient(make_app(), base_url="https://testserver")
    cookie = client.post("/api/auth/register", json=NEW).headers["set-cookie"]
    assert cookie.startswith("__Host-fl_session=")
    assert "Secure" in cookie and "Path=/" in cookie and "Domain" not in cookie


def test_secure_session_works_over_https(make_app):
    client = TestClient(make_app(secure_cookies=True), base_url="https://testserver")
    client.post("/api/auth/register", json=NEW)
    assert client.get("/api/auth/me").status_code == 200
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401


def test_secure_cookies_can_be_turned_off_for_local_development(make_app, monkeypatch):
    monkeypatch.setenv("FAMILJELIV_SECURE_COOKIES", "0")
    client = TestClient(make_app())
    cookie = client.post("/api/auth/register", json=NEW).headers["set-cookie"]
    assert cookie.startswith("fl_session=") and "Secure" not in cookie
    assert client.get("/api/auth/me").status_code == 200


def test_hsts_header_when_secure(make_app):
    r = TestClient(make_app(secure_cookies=True), base_url="https://testserver").get("/")
    assert r.headers["strict-transport-security"].startswith("max-age=31536000")


def test_no_hsts_without_https(make_app):
    assert "strict-transport-security" not in TestClient(make_app(secure_cookies=False)).get("/").headers


def test_docs_are_hidden_by_default(make_app, monkeypatch):
    monkeypatch.delenv("FAMILJELIV_API_DOCS", raising=False)
    client = TestClient(make_app(secure_cookies=False))
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404, path


def test_docs_can_be_turned_on(make_app, monkeypatch):
    monkeypatch.setenv("FAMILJELIV_API_DOCS", "1")
    client = TestClient(make_app(secure_cookies=False))
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_chunked_body_over_limit_is_rejected(client):
    """#16: en kropp utan Content-Length (chunked) passerade storleksgränsen och lästes in helt."""
    r = client.post("/api/auth/login", content=(b"x" * 65536 for _ in range(32)),
                    headers={"content-type": "application/json"})
    assert r.status_code == 413
    assert r.json()["detail"] == "För stor förfrågan"


def test_small_chunked_body_still_works(client, user):
    """#16: gränsen får inte stoppa vanliga chunked-förfrågningar."""
    import json
    body = json.dumps({"email": "johanna@example.com", "password": "hemligt123"}).encode()
    r = client.post("/api/auth/login", content=(body[i:i + 5] for i in range(0, len(body), 5)),
                    headers={"content-type": "application/json"})
    assert r.status_code == 200


def test_validation_errors_do_not_echo_input(client):
    """#16: 422-svaret ekade tillbaka hela indatat (även lösenord)."""
    r = client.post("/api/auth/login", json={"email": "a@example.com", "password": "A" * 300})
    assert r.status_code == 422
    assert "AAAA" not in r.text
    assert r.json()["detail"][0]["msg"]
