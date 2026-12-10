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
