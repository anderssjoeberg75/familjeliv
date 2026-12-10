import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def app(tmp_path):
    app = create_app(db_path=str(tmp_path / "test.db"))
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
