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


def _plan_pasta(client, day="2026-12-12", ingredients=("pasta", "ost")):
    rid = client.post("/api/recipes", json={"name": "Pasta", "ingredients": list(ingredients)}).json()["id"]
    client.put(f"/api/meals/{day}", json={"recipe_id": rid})
    return rid


def _buy_everything(client):
    for i in items(client):
        client.patch(f"/api/shopping/{i['id']}", json={"checked": True})
    client.delete("/api/shopping/checked")


def test_from_meals_does_not_readd_after_clearing_checked(client, user):
    """Bugg #13: efter "Rensa avbockade" lade "Hämta från middagar" till de redan köpta
    ingredienserna igen, eftersom dubblettskyddet satt på själva varuraden."""
    _plan_pasta(client)
    assert client.post("/api/shopping/from-meals?week=2026-W50").json() == {"added": 2}
    _buy_everything(client)
    assert client.post("/api/shopping/from-meals?week=2026-W50").json() == {"added": 0}
    assert items(client) == []


def test_from_meals_adds_new_dinner_after_clearing(client, user):
    _plan_pasta(client)
    client.post("/api/shopping/from-meals?week=2026-W50")
    _buy_everything(client)
    _plan_pasta(client, day="2026-12-13", ingredients=("lax",))
    assert client.post("/api/shopping/from-meals?week=2026-W50").json() == {"added": 1}
    assert [i["name"] for i in items(client)] == ["lax"]


def test_migration_remembers_keys_already_on_the_list(tmp_path):
    """Bugg #13: nycklar för varor som redan ligger på listan förs över vid uppgradering."""
    import sqlite3
    from app import db as database
    conn = sqlite3.connect(str(tmp_path / "old.db"), isolation_level=None)
    conn.row_factory = sqlite3.Row
    database.migrate(conn, upto=10)
    conn.execute("INSERT INTO households (id, name) VALUES (1, 'x')")
    conn.execute("INSERT INTO shopping_items (household_id, name, category, source_key) VALUES (1, 'v1:a', 'v1:b', 'meal:k')")
    database.migrate(conn)
    rows = [tuple(r) for r in conn.execute("SELECT household_id, source_key FROM shopping_added_keys")]
    conn.close()
    assert rows == [(1, "meal:k")]


# --- #20: nyckeln byggde på ingrediensens position, så en ändrad recept gav fel ingredienser ---

def _tacos(client, ingredients):
    rid = client.post("/api/recipes", json={"name": "Tacos", "ingredients": ingredients}).json()["id"]
    client.put("/api/meals/2026-12-11", json={"recipe_id": rid})
    return rid


def _names(client):
    return sorted(i["name"] for i in client.get("/api/shopping").json()["items"])


def test_from_meals_after_ingredient_added_first(client, user):
    """#20: en ny ingrediens först i receptet lades aldrig till och tacoskal dubblerades."""
    rid = _tacos(client, ["färs", "tacoskal"])
    assert client.post("/api/shopping/from-meals?week=2026-W50").json() == {"added": 2}
    client.put(f"/api/recipes/{rid}", json={"name": "Tacos", "ingredients": ["gräddfil", "färs", "tacoskal"]})
    assert client.post("/api/shopping/from-meals?week=2026-W50").json() == {"added": 1}
    assert _names(client) == ["färs", "gräddfil", "tacoskal"]


def test_from_meals_after_ingredient_replaced(client, user):
    """#20: en ny ingrediens på en borttagen ingrediens plats lades inte till."""
    rid = _tacos(client, ["färs", "tacoskal"])
    client.post("/api/shopping/from-meals?week=2026-W50")
    client.put(f"/api/recipes/{rid}", json={"name": "Tacos", "ingredients": ["färs", "salsa"]})
    assert client.post("/api/shopping/from-meals?week=2026-W50").json() == {"added": 1}
    assert _names(client) == ["färs", "salsa", "tacoskal"]


def test_ingredient_key_ignores_case_and_spaces():
    from app.shopping_logic import ingredient_key
    k = b"k" * 32
    assert ingredient_key(k, "2026-12-11", 1, "Färs ") == ingredient_key(k, "2026-12-11", 1, " färs")
    assert ingredient_key(k, "2026-12-11", 1, "färs") != ingredient_key(k, "2026-12-12", 1, "färs")
    assert ingredient_key(k, "2026-12-11", 1, "färs") != ingredient_key(k, "2026-12-11", 2, "färs")
    assert ingredient_key(k, "2026-12-11", 1, "färs") != ingredient_key(b"x" * 32, "2026-12-11", 1, "färs")


def test_ingredient_text_is_not_in_the_keys(app, client, user):
    """#20: nyckeln lagras okrypterat, så ingrediensens text får inte synas i den."""
    _tacos(client, ["Hemlighetsfärs"])
    client.post("/api/shopping/from-meals?week=2026-W50")
    keys = [r[0] for r in app.state.db.execute("SELECT source_key FROM shopping_added_keys")]
    keys += [r[0] for r in app.state.db.execute("SELECT source_key FROM shopping_items")]
    assert keys and not any("emlighet" in (k or "").lower() for k in keys)


def test_old_position_keys_are_converted_without_duplicates(app, client, user):
    """#20: listor från före uppdateringen har nycklar med position; de ska inte ge dubbletter."""
    rid = _tacos(client, ["färs", "tacoskal"])
    client.post("/api/shopping/from-meals?week=2026-W50")
    db = app.state.db
    db.execute("DELETE FROM shopping_added_keys")
    db.execute("UPDATE shopping_items SET source_key = NULL")
    hid = db.execute("SELECT household_id FROM users").fetchone()[0]
    for i in range(2):
        db.execute("INSERT INTO shopping_added_keys (household_id, source_key) VALUES (?, ?)",
                   (hid, f"meal:2026-12-11:{rid}:{i}"))
    assert client.post("/api/shopping/from-meals?week=2026-W50").json() == {"added": 0}
    assert _names(client) == ["färs", "tacoskal"]
    old = db.execute("SELECT COUNT(*) FROM shopping_added_keys WHERE source_key LIKE 'meal:%'").fetchone()[0]
    assert old == 0
