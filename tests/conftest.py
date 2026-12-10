import pytest
from fastapi.testclient import TestClient

from app import crypto
from app.main import create_app

# Cheaper Argon2id key derivation in tests only; production keeps the strong defaults.
crypto.KDF_PARAMS = {"time_cost": 1, "memory_cost": 8 * 1024, "parallelism": 1}


@pytest.fixture
def app(tmp_path):
    # Plain http in tests (TestClient talks to http://testserver); production defaults to Secure.
    app = create_app(db_path=str(tmp_path / "test.db"), secure_cookies=False)
    yield app
    app.state.db.close()


@pytest.fixture
def client(app):
    return TestClient(app)


@pytest.fixture
def user(client):
    """A registered and logged-in user (cookie kept on the client)."""
    r = client.post("/api/auth/register", json={
        "name": "Johanna", "email": "johanna@example.com",
        "password": "hemligt123", "household": "Familjen Svensson",
    })
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    """Attempt counters are global; each test starts from zero."""
    from app import ratelimit
    ratelimit.clear()
    yield
    ratelimit.clear()


@pytest.fixture(autouse=True)
def no_network(request, monkeypatch):
    """Tests never call real APIs; a test that needs one patches app.external.get_json.
    tests/test_external.py tests get_json itself, against a mocked httpx transport."""
    from app import external

    if request.module.__name__.endswith("test_external"):
        return

    def blocked(url, params=None):
        raise AssertionError(f"Nätverksanrop i test: {url}")
    monkeypatch.setattr(external, "get_json", blocked)
