"""Data from one household must never be visible to another."""


def login_other_household(client):
    client.post("/api/auth/logout")
    client.post("/api/auth/register", json={
        "name": "Främling", "email": "other@example.com", "password": "hemligt123", "household": "Annan",
    })


def test_recipes_are_private_to_household(client, user):
    client.post("/api/recipes", json={"name": "Hemligt recept"})
    login_other_household(client)
    assert client.get("/api/recipes").json()["recipes"] == []


def test_cannot_edit_other_households_recipe(client, user):
    rid = client.post("/api/recipes", json={"name": "Lasagne"}).json()["id"]
    login_other_household(client)
    assert client.put(f"/api/recipes/{rid}", json={"name": "Kapad"}).status_code == 404
    assert client.delete(f"/api/recipes/{rid}").status_code == 404


def test_meal_plan_is_private_to_household(client, user):
    client.put("/api/meals/2026-12-07", json={"title": "Tacos"})
    login_other_household(client)
    assert client.get("/api/meals?week=2026-W50").json()["days"][0]["title"] is None


def test_added_shopping_keys_belong_to_household(app, client, user):
    """Ny tabell shopping_added_keys (#13): varje hushåll har sina egna nycklar."""
    rid = client.post("/api/recipes", json={"name": "Pasta", "ingredients": ["pasta"]}).json()["id"]
    client.put("/api/meals/2026-12-12", json={"recipe_id": rid})
    client.post("/api/shopping/from-meals?week=2026-W50")
    login_other_household(client)
    rid2 = client.post("/api/recipes", json={"name": "Pasta", "ingredients": ["pasta"]}).json()["id"]
    client.put("/api/meals/2026-12-12", json={"recipe_id": rid2})
    assert client.post("/api/shopping/from-meals?week=2026-W50").json() == {"added": 1}
    rows = app.state.db.execute("SELECT DISTINCT household_id FROM shopping_added_keys").fetchall()
    assert len(rows) == 2
