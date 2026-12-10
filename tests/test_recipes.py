LASAGNE = {
    "name": "Lasagne med köttfärssås",
    "emoji": "🍝",
    "ingredients": ["500 g köttfärs", "1 paket lasagneplattor", "Krossade tomater"],
    "instructions": "Bryn färsen ...",
    "tags": ["vardag", "barnvänligt"],
}


def test_create_and_list_recipe(client, user):
    r = client.post("/api/recipes", json=LASAGNE)
    assert r.status_code == 201
    recipes = client.get("/api/recipes").json()["recipes"]
    assert len(recipes) == 1
    assert recipes[0]["name"] == "Lasagne med köttfärssås"
    assert recipes[0]["ingredients"] == LASAGNE["ingredients"]
    assert recipes[0]["tags"] == ["vardag", "barnvänligt"]


def test_recipe_requires_name(client, user):
    assert client.post("/api/recipes", json={"name": ""}).status_code == 422


def test_update_recipe(client, user):
    rid = client.post("/api/recipes", json=LASAGNE).json()["id"]
    r = client.put(f"/api/recipes/{rid}", json={**LASAGNE, "name": "Vegolasagne"})
    assert r.status_code == 200
    assert client.get(f"/api/recipes/{rid}").json()["name"] == "Vegolasagne"


def test_delete_recipe(client, user):
    rid = client.post("/api/recipes", json=LASAGNE).json()["id"]
    assert client.delete(f"/api/recipes/{rid}").status_code == 204
    assert client.get(f"/api/recipes/{rid}").status_code == 404


def test_recipes_require_login(client):
    assert client.get("/api/recipes").status_code == 401


def test_search_recipes_by_name_or_tag(client, user):
    client.post("/api/recipes", json=LASAGNE)
    client.post("/api/recipes", json={"name": "Fiskgratäng", "tags": ["fisk"]})
    names = lambda q: [r["name"] for r in client.get(f"/api/recipes?q={q}").json()["recipes"]]
    assert names("fisk") == ["Fiskgratäng"]
    assert names("barnvänligt") == ["Lasagne med köttfärssås"]
