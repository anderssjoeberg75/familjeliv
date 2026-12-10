"""Bug: the dashboard fires several requests at once. FastAPI runs sync endpoints in a thread pool,
and one shared sqlite3 connection used from several threads failed with
'InterfaceError: bad parameter or other API misuse'."""
from concurrent.futures import ThreadPoolExecutor


def test_parallel_requests_do_not_break_the_database(client, user):
    for i in range(5):
        client.post("/api/events", json={"title": f"E{i}", "date": "2026-12-10"})
        client.post("/api/shopping", json={"name": f"vara {i}"})
    paths = ["/api/events?start=2026-12-01&end=2026-12-31", "/api/shopping",
             "/api/meals?week=2026-W50", "/api/notes?kind=message", "/api/users"] * 30

    def get(path):
        return client.get(path).status_code

    with ThreadPoolExecutor(max_workers=12) as pool:
        codes = list(pool.map(get, paths))
    assert codes == [200] * len(paths)


# ---- Bugg #6: flerstegsoperationer var inte atomära -------------------------------------------
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app import keys
from app.db import Database


def test_transaction_rolls_back_on_error(app):
    db = app.state.db
    before = db.execute("SELECT COUNT(*) FROM households").fetchone()[0]
    with pytest.raises(RuntimeError):
        with db.transaction():
            db.execute("INSERT INTO households (name) VALUES ('a')")
            db.execute("INSERT INTO households (name) VALUES ('b')")
            raise RuntimeError("boom")
    assert db.execute("SELECT COUNT(*) FROM households").fetchone()[0] == before


def test_transaction_commits(app):
    db = app.state.db
    with db.transaction():
        db.execute("INSERT INTO households (name) VALUES ('a')")
    assert db.execute("SELECT COUNT(*) FROM households WHERE name = 'a'").fetchone()[0] == 1


def test_other_threads_wait_for_a_transaction(app):
    db = app.state.db
    seen = []
    with db.transaction():
        db.execute("INSERT INTO households (name) VALUES ('mitt i')")
        t = threading.Thread(target=lambda: seen.append(
            db.execute("SELECT COUNT(*) FROM households WHERE name = 'mitt i'").fetchone()[0]))
        t.start()
        time.sleep(0.05)
        assert seen == []          # blocked until COMMIT
    t.join()
    assert seen == [1]


def test_register_failure_leaves_no_orphan_household(app, monkeypatch):
    """Bugg #6: om ett steg i registreringen misslyckades blev ett hushåll utan medlemmar kvar."""
    def boom(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setattr(keys, "save_invite", boom)
    client = TestClient(app, raise_server_exceptions=False)
    before = app.state.db.execute("SELECT COUNT(*) FROM households").fetchone()[0]
    r = client.post("/api/auth/register", json={"name": "Anna", "email": "a@example.com", "password": "hemligt123"})
    assert r.status_code == 500
    assert app.state.db.execute("SELECT COUNT(*) FROM households").fetchone()[0] == before


def _two_admins(app):
    a, b = TestClient(app), TestClient(app)
    a.post("/api/auth/register", json={"name": "Anna", "email": "a@example.com", "password": "hemligt123"})
    code = a.get("/api/household").json()["invite_code"]
    b_id = b.post("/api/auth/register", json={"name": "Bo", "email": "b@example.com", "password": "hemligt123",
                                              "invite_code": code}).json()["user"]["id"]
    a.patch(f"/api/household/members/{b_id}", json={"role": "admin"})
    a_id = a.get("/api/auth/me").json()["user"]["id"]
    return a, b, a_id, b_id


def _slow_admin_count(monkeypatch):
    """Widens the gap between "count the other admins" and the write, as a busy server would."""
    original = Database.execute

    def slow(self, sql, params=()):
        result = original(self, sql, params)
        if "role = 'admin'" in sql and "COUNT" in sql:
            time.sleep(0.1)
        return result
    monkeypatch.setattr(Database, "execute", slow)


def _admins(app):
    return app.state.db.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'").fetchone()[0]


def test_concurrent_demotion_keeps_one_admin(app, monkeypatch):
    """Bugg #6: två admins som samtidigt gjorde varandra till medlemmar lämnade hushållet utan admin."""
    a, b, a_id, b_id = _two_admins(app)
    _slow_admin_count(monkeypatch)
    ta = threading.Thread(target=lambda: a.patch(f"/api/household/members/{b_id}", json={"role": "member"}))
    tb = threading.Thread(target=lambda: b.patch(f"/api/household/members/{a_id}", json={"role": "member"}))
    ta.start(); tb.start(); ta.join(); tb.join()
    assert _admins(app) == 1


def test_concurrent_remove_and_demote_keeps_one_admin(app, monkeypatch):
    """Bugg #6: A tar bort B samtidigt som B gör A till medlem → 0 admins."""
    a, b, a_id, b_id = _two_admins(app)
    _slow_admin_count(monkeypatch)
    ta = threading.Thread(target=lambda: a.delete(f"/api/household/members/{b_id}"))
    tb = threading.Thread(target=lambda: b.patch(f"/api/household/members/{a_id}", json={"role": "member"}))
    ta.start(); tb.start(); ta.join(); tb.join()
    assert _admins(app) >= 1
