"""The shared recipe bank: recipes every logged-in user can browse, whatever their household."""

CURRY = {"name": "Mormors currygryta", "emoji": "🍛", "ingredients": ["600 g kycklingfilé", "2 dl grädde"],
         "instructions": "Bryn och puttra.", "tags": ["barnvänligt"]}


def switch_to_other_household(client, name="Tobbe"):
    client.post("/api/auth/logout")
    client.post("/api/auth/register", json={"name": name, "email": f"{name.lower()}@example.com",
                                            "password": "hemligt123", "household": "Grannarna"})


def bank(client, query=""):
    return client.get(f"/api/recipebank{query}").json()["recipes"]


def test_bank_is_seeded_with_classic_dinners(client, user):
    recipes = bank(client)
    assert len(recipes) >= 15
    names = [r["name"] for r in recipes]
    assert "Köttbullar med potatismos" in names
    assert all(r["author"] == "Familjeliv" for r in recipes)
    assert all(r["mine"] is False for r in recipes)


def test_seeded_bank_recipes_are_not_in_own_recipe_list(client, user):
    assert client.get("/api/recipes").json()["recipes"] == []


def test_shared_recipe_is_visible_to_other_households(client, user):
    client.post("/api/recipes", json={**CURRY, "shared": True})
    switch_to_other_household(client)
    found = [r for r in bank(client) if r["name"] == "Mormors currygryta"]
    assert len(found) == 1
    assert found[0]["author"] == "Johanna"
    assert found[0]["ingredients"] == CURRY["ingredients"]
    assert found[0]["mine"] is False


def test_own_shared_recipe_is_marked_mine(client, user):
    client.post("/api/recipes", json={**CURRY, "shared": True})
    mine = [r for r in bank(client) if r["name"] == "Mormors currygryta"][0]
    assert mine["mine"] is True


def test_private_recipe_is_not_in_bank(client, user):
    client.post("/api/recipes", json=CURRY)
    assert "Mormors currygryta" not in [r["name"] for r in bank(client)]
    assert client.get("/api/recipes").json()["recipes"][0]["shared"] is False


def test_unsharing_removes_recipe_from_bank(client, user):
    rid = client.post("/api/recipes", json={**CURRY, "shared": True}).json()["id"]
    client.put(f"/api/recipes/{rid}", json={**CURRY, "shared": False})
    assert "Mormors currygryta" not in [r["name"] for r in bank(client)]


def test_other_household_cannot_change_shared_recipe(client, user):
    rid = client.post("/api/recipes", json={**CURRY, "shared": True}).json()["id"]
    switch_to_other_household(client)
    assert client.put(f"/api/recipes/{rid}", json={**CURRY, "name": "Kapad"}).status_code == 404
    assert client.delete(f"/api/recipes/{rid}").status_code == 404


def test_seeded_bank_recipe_cannot_be_changed_by_anyone(client, user):
    rid = bank(client)[0]["id"]
    assert client.put(f"/api/recipes/{rid}", json=CURRY).status_code == 404
    assert client.delete(f"/api/recipes/{rid}").status_code == 404


def test_save_bank_recipe_copies_it_to_own_household(client, user):
    rid = client.post("/api/recipes", json={**CURRY, "shared": True}).json()["id"]
    switch_to_other_household(client)
    r = client.post(f"/api/recipebank/{rid}/save")
    assert r.status_code == 201
    copy = r.json()
    assert copy["id"] != rid
    assert copy["name"] == "Mormors currygryta"
    assert copy["source_id"] == rid
    assert copy["shared"] is False  # a copy does not show up in the bank a second time
    assert [x["name"] for x in client.get("/api/recipes").json()["recipes"]] == ["Mormors currygryta"]


def test_saving_twice_returns_the_existing_copy(client, user):
    rid = bank(client)[0]["id"]
    first = client.post(f"/api/recipebank/{rid}/save")
    second = client.post(f"/api/recipebank/{rid}/save")
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert len(client.get("/api/recipes").json()["recipes"]) == 1


def test_editing_the_copy_leaves_the_original_alone(client, user):
    rid = client.post("/api/recipes", json={**CURRY, "shared": True}).json()["id"]
    switch_to_other_household(client)
    cid = client.post(f"/api/recipebank/{rid}/save").json()["id"]
    client.put(f"/api/recipes/{cid}", json={**CURRY, "name": "Vår currygryta"})
    assert "Mormors currygryta" in [r["name"] for r in bank(client)]


def test_copy_survives_when_original_is_deleted(client, user):
    rid = client.post("/api/recipes", json={**CURRY, "shared": True}).json()["id"]
    client.post("/api/auth/logout")
    switch_to_other_household(client)
    cid = client.post(f"/api/recipebank/{rid}/save").json()["id"]
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"email": "johanna@example.com", "password": "hemligt123"})
    client.delete(f"/api/recipes/{rid}")
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"email": "tobbe@example.com", "password": "hemligt123"})
    copy = client.get(f"/api/recipes/{cid}").json()
    assert copy["name"] == "Mormors currygryta" and copy["source_id"] is None


def test_save_unknown_or_private_recipe_is_404(client, user):
    rid = client.post("/api/recipes", json=CURRY).json()["id"]
    switch_to_other_household(client)
    assert client.post(f"/api/recipebank/{rid}/save").status_code == 404
    assert client.post("/api/recipebank/999999/save").status_code == 404


def test_search_bank_by_name_ingredient_or_tag(client, user):
    client.post("/api/recipes", json={**CURRY, "shared": True})
    assert [r["name"] for r in bank(client, "?q=mormors")] == ["Mormors currygryta"]
    assert "Mormors currygryta" in [r["name"] for r in bank(client, "?q=kycklingfilé")]
    veg = bank(client, "?tag=vegetariskt")
    assert veg and all("vegetariskt" in r["tags"] for r in veg)


def test_bank_shows_which_recipes_the_household_already_saved(client, user):
    rid = bank(client)[0]["id"]
    client.post(f"/api/recipebank/{rid}/save")
    entry = [r for r in bank(client) if r["id"] == rid][0]
    assert entry["saved"] is True


def test_bank_requires_login(client):
    assert client.get("/api/recipebank").status_code == 401


def test_other_households_shared_recipes_show_up_as_tips(client, user):
    client.post("/api/recipes", json={**CURRY, "shared": True})
    switch_to_other_household(client)
    tips = client.get("/api/recipes/suggestions?count=50").json()["suggestions"]
    hit = [t for t in tips if t["name"] == "Mormors currygryta"]
    assert hit and hit[0]["source"] == "tips" and hit[0]["id"] is not None
