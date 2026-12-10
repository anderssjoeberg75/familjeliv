from datetime import date, timedelta


def test_suggestions_come_from_catalog_when_no_recipes(client, user):
    r = client.get("/api/recipes/suggestions?count=3")
    s = r.json()["suggestions"]
    assert len(s) == 3
    assert all(x["source"] == "tips" for x in s)
    assert all(x["ingredients"] for x in s)


def test_own_recipes_not_planned_recently_are_suggested_first(client, user):
    rid = client.post("/api/recipes", json={"name": "Mormors köttbullar"}).json()["id"]
    s = client.get("/api/recipes/suggestions?count=3").json()["suggestions"]
    assert s[0]["id"] == rid
    assert s[0]["source"] == "egna"


def test_recently_planned_recipe_not_suggested(client, user):
    rid = client.post("/api/recipes", json={"name": "Pizza"}).json()["id"]
    recent = (date.today() - timedelta(days=3)).isoformat()
    client.put(f"/api/meals/{recent}", json={"recipe_id": rid})
    names = [x["name"] for x in client.get("/api/recipes/suggestions?count=10").json()["suggestions"]]
    assert "Pizza" not in names


def test_catalog_dish_with_same_name_as_own_recipe_is_skipped(client, user):
    client.post("/api/recipes", json={"name": "Tacos med köttfärs"})
    names = [x["name"] for x in client.get("/api/recipes/suggestions?count=50").json()["suggestions"]]
    assert names.count("Tacos med köttfärs") == 1


def test_save_catalog_tip_as_own_recipe(client, user):
    tip = client.get("/api/recipes/suggestions?count=1").json()["suggestions"][0]
    r = client.post("/api/recipes", json={k: tip[k] for k in ("name", "emoji", "ingredients", "instructions", "tags")})
    assert r.status_code == 201
    assert client.get("/api/recipes").json()["recipes"][0]["name"] == tip["name"]


def test_suggestions_can_filter_by_tag(client, user):
    s = client.get("/api/recipes/suggestions?count=20&tag=vegetariskt").json()["suggestions"]
    assert s and all("vegetariskt" in x["tags"] for x in s)
