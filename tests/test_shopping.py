def items(client):
    return client.get("/api/shopping").json()["items"]


def test_add_item_gets_category(client, user):
    r = client.post("/api/shopping", json={"name": "Mjölk"})
    assert r.status_code == 201
    assert items(client)[0]["category"] == "Mejeri"
    assert items(client)[0]["checked"] is False


def test_add_several_items_from_comma_list(client, user):
    r = client.post("/api/shopping", json={"name": "Glögg, pepparkakor,  ,mjölk"})
    assert [i["name"] for i in r.json()["items"]] == ["Glögg", "pepparkakor", "mjölk"]
    assert len(items(client)) == 3


def test_empty_item_rejected(client, user):
    assert client.post("/api/shopping", json={"name": "  "}).status_code == 422


def test_check_and_uncheck_item(client, user):
    iid = client.post("/api/shopping", json={"name": "Bröd"}).json()["items"][0]["id"]
    client.patch(f"/api/shopping/{iid}", json={"checked": True})
    assert items(client)[0]["checked"] is True
    client.patch(f"/api/shopping/{iid}", json={"checked": False})
    assert items(client)[0]["checked"] is False


def test_unchecked_items_listed_first(client, user):
    a = client.post("/api/shopping", json={"name": "Äpplen"}).json()["items"][0]["id"]
    client.post("/api/shopping", json={"name": "Bröd"})
    client.patch(f"/api/shopping/{a}", json={"checked": True})
    assert [i["name"] for i in items(client)] == ["Bröd", "Äpplen"]


def test_clear_checked_items(client, user):
    a = client.post("/api/shopping", json={"name": "Äpplen"}).json()["items"][0]["id"]
    client.post("/api/shopping", json={"name": "Bröd"})
    client.patch(f"/api/shopping/{a}", json={"checked": True})
    assert client.delete("/api/shopping/checked").status_code == 204
    assert [i["name"] for i in items(client)] == ["Bröd"]


def test_delete_item(client, user):
    iid = client.post("/api/shopping", json={"name": "Bröd"}).json()["items"][0]["id"]
    assert client.delete(f"/api/shopping/{iid}").status_code == 204
    assert items(client) == []


def test_other_household_cannot_touch_items(client, user):
    iid = client.post("/api/shopping", json={"name": "Bröd"}).json()["items"][0]["id"]
    client.post("/api/auth/logout")
    client.post("/api/auth/register", json={"name": "X", "email": "x@example.com", "password": "hemligt123"})
    assert items(client) == []
    assert client.patch(f"/api/shopping/{iid}", json={"checked": True}).status_code == 404
    assert client.delete(f"/api/shopping/{iid}").status_code == 404


def test_add_ingredients_from_week_meals(client, user):
    rid = client.post("/api/recipes", json={
        "name": "Lasagne", "ingredients": ["500 g köttfärs", "Krossade tomater"]}).json()["id"]
    rid2 = client.post("/api/recipes", json={
        "name": "Tacos", "ingredients": ["500 g köttfärs", "Tacoskal"]}).json()["id"]
    client.put("/api/meals/2026-12-08", json={"recipe_id": rid})
    client.put("/api/meals/2026-12-10", json={"recipe_id": rid2})
    client.put("/api/meals/2026-12-11", json={"title": "Rester"})
    r = client.post("/api/shopping/from-meals?week=2026-W50")
    assert r.status_code == 200
    assert r.json()["added"] == 4
    listed = items(client)
    assert {i["name"] for i in listed} == {"köttfärs", "Krossade tomater", "Tacoskal"}
    farse = [i for i in listed if i["name"] == "köttfärs"]
    assert len(farse) == 2  # one per recipe, each with its own quantity and source
    assert {i["source"] for i in farse} == {"Lasagne", "Tacos"}


def test_from_meals_is_idempotent(client, user):
    rid = client.post("/api/recipes", json={"name": "Soppa", "ingredients": ["Lök"]}).json()["id"]
    client.put("/api/meals/2026-12-08", json={"recipe_id": rid})
    client.post("/api/shopping/from-meals?week=2026-W50")
    r = client.post("/api/shopping/from-meals?week=2026-W50")
    assert r.json()["added"] == 0
    assert len(items(client)) == 1


def test_shopping_requires_login(client):
    assert client.get("/api/shopping").status_code == 401


def test_decimal_comma_quantity_is_one_item(client, user):
    """Bugg #7: "1,5 dl grädde" blev två varor ("1" och "5 dl grädde")."""
    r = client.post("/api/shopping", json={"name": "1,5 dl grädde"})
    assert [(i["quantity"], i["name"]) for i in r.json()["items"]] == [("1,5 dl", "grädde")]
