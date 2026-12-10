def test_week_returns_seven_days_monday_first(client, user):
    days = client.get("/api/meals?week=2026-W50").json()["days"]
    assert [d["date"] for d in days] == [
        "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10",
        "2026-12-11", "2026-12-12", "2026-12-13",
    ]
    assert all(d["title"] is None for d in days)


def test_set_dinner_for_a_day(client, user):
    r = client.put("/api/meals/2026-12-08", json={"title": "Köttbullar med potatismos"})
    assert r.status_code == 200
    days = client.get("/api/meals?week=2026-W50").json()["days"]
    assert days[1]["title"] == "Köttbullar med potatismos"


def test_setting_dinner_again_replaces_it(client, user):
    client.put("/api/meals/2026-12-08", json={"title": "Pizza"})
    client.put("/api/meals/2026-12-08", json={"title": "Soppa"})
    assert client.get("/api/meals?week=2026-W50").json()["days"][1]["title"] == "Soppa"


def test_dinner_can_link_a_recipe(client, user):
    rid = client.post("/api/recipes", json={"name": "Lasagne", "emoji": "🍝"}).json()["id"]
    client.put("/api/meals/2026-12-09", json={"recipe_id": rid})
    day = client.get("/api/meals?week=2026-W50").json()["days"][2]
    assert day["recipe_id"] == rid
    assert day["title"] == "Lasagne"
    assert day["emoji"] == "🍝"


def test_dinner_needs_title_or_recipe(client, user):
    assert client.put("/api/meals/2026-12-09", json={}).status_code == 422


def test_clear_dinner(client, user):
    client.put("/api/meals/2026-12-08", json={"title": "Pizza"})
    assert client.delete("/api/meals/2026-12-08").status_code == 204
    assert client.get("/api/meals?week=2026-W50").json()["days"][1]["title"] is None


def test_invalid_date_rejected(client, user):
    assert client.put("/api/meals/2026-13-40", json={"title": "x"}).status_code == 422


def test_invalid_week_rejected(client, user):
    assert client.get("/api/meals?week=nonsense").status_code == 422


def test_meals_require_login(client):
    assert client.get("/api/meals?week=2026-W50").status_code == 401


def test_week_crossing_year_boundary(client, user):
    days = client.get("/api/meals?week=2026-W53").json()["days"]
    assert days[0]["date"] == "2026-12-28"
    assert days[-1]["date"] == "2027-01-03"


def test_meal_date_outside_allowed_years_is_rejected(client, user):
    """Bugg #8: datum nära år 1 och 9999 ska avvisas i stället för att kunna ge 500."""
    assert client.put("/api/meals/0001-01-01", json={"title": "x"}).status_code == 422
    assert client.get("/api/meals?week=9999-W52").status_code == 422


def test_deleting_planned_recipe_keeps_meal_title(app, client, user):
    """Bugg #10: när ett planerat recept togs bort försvann middagen tyst och en rad med både
    title och recipe_id NULL blev kvar. Nu står middagen kvar som fritext med receptets namn."""
    rid = client.post("/api/recipes", json={"name": "Tacos", "emoji": "🌮"}).json()["id"]
    client.put("/api/meals/2026-12-11", json={"recipe_id": rid})
    assert client.delete(f"/api/recipes/{rid}").status_code == 204
    day = [d for d in client.get("/api/meals?week=2026-W50").json()["days"] if d["date"] == "2026-12-11"][0]
    assert day["title"] == "Tacos" and day["recipe_id"] is None
    raw = app.state.db.execute("SELECT title FROM meals").fetchone()["title"]
    assert "Tacos" not in raw   # still encrypted


def test_deleting_recipe_keeps_meal_with_own_title(client, user):
    rid = client.post("/api/recipes", json={"name": "Tacos"}).json()["id"]
    client.put("/api/meals/2026-12-11", json={"title": "Fredagstacos", "recipe_id": rid})
    client.delete(f"/api/recipes/{rid}")
    day = [d for d in client.get("/api/meals?week=2026-W50").json()["days"] if d["date"] == "2026-12-11"][0]
    assert day["title"] == "Fredagstacos"


def test_migration_removes_empty_meal_rows(tmp_path):
    """Bugg #10: rader som redan blivit tomma städas bort av en migrering."""
    import sqlite3
    from app import db as database
    path = str(tmp_path / "old.db")
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    database.migrate(conn, upto=9)  # before the clean-up migration
    conn.execute("INSERT INTO households (id, name) VALUES (1, 'x')")
    conn.execute("INSERT INTO meals (household_id, date, title, recipe_id) VALUES (1, '2026-12-11', NULL, NULL)")
    conn.execute("INSERT INTO meals (household_id, date, title, recipe_id) VALUES (1, '2026-12-12', 'v1:x', NULL)")
    database.migrate(conn)
    rows = [r["date"] for r in conn.execute("SELECT date FROM meals")]
    conn.close()
    assert rows == ["2026-12-12"]
