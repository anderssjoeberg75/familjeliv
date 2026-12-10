"""All household data is encrypted with the household's own key. The key itself is only stored
locked with a member's password, with the invite code, or with an active session's cookie, so a
copy of the database alone does not reveal anything."""

SECRETS = ["Familjen Svensson", "Johanna", "Hemlig lasagne", "färs från bonden", "Lägg i lager",
           "Hemligt-tag", "Hemlig middag", "Hemlig vara", "7.25 kg", "Hemligt möte", "Hemlig plats",
           "Hemlig anteckning", "Tobbe-hemlis"]


def all_stored_text(app) -> str:
    db = app.state.db
    tables = [r["name"] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    parts = []
    for t in tables:
        for row in db.execute(f"SELECT * FROM {t}"):
            parts.extend(str(v) for v in tuple(row))
    return "\n".join(parts)


def fill_household(client):
    rid = client.post("/api/recipes", json={"name": "Hemlig lasagne", "ingredients": ["färs från bonden"],
                                            "instructions": "Lägg i lager", "tags": ["Hemligt-tag"]}).json()["id"]
    client.put("/api/meals/2026-12-08", json={"title": "Hemlig middag"})
    client.put("/api/meals/2026-12-09", json={"recipe_id": rid})
    client.post("/api/shopping", json={"name": "7.25 kg Hemlig vara"})
    client.post("/api/events", json={"title": "Hemligt möte", "date": "2026-12-10", "place": "Hemlig plats",
                                     "who": "Johanna"})
    client.post("/api/notes", json={"kind": "note", "text": "Hemlig anteckning"})
    client.post("/api/notes", json={"kind": "message", "text": "x", "to": "Tobbe-hemlis"})


def test_nothing_readable_is_stored_in_the_database(app, client, user):
    fill_household(client)
    stored = all_stored_text(app)
    for secret in SECRETS:
        assert secret not in stored, secret


def test_household_can_still_read_everything(client, user):
    fill_household(client)
    assert client.get("/api/recipes").json()["recipes"][0]["ingredients"] == ["färs från bonden"]
    assert client.get("/api/meals?week=2026-W50").json()["days"][1]["title"] == "Hemlig middag"
    assert client.get("/api/meals?week=2026-W50").json()["days"][2]["title"] == "Hemlig lasagne"
    item = client.get("/api/shopping").json()["items"][0]
    assert (item["quantity"], item["name"]) == ("7.25 kg", "Hemlig vara")
    assert client.get("/api/events?start=2026-12-10&end=2026-12-10").json()["events"][0]["place"] == "Hemlig plats"
    assert client.get("/api/notes?kind=note").json()["notes"][0]["text"] == "Hemlig anteckning"
    assert client.get("/api/household").json()["name"] == "Familjen Svensson"
    assert client.get("/api/auth/me").json()["user"]["name"] == "Johanna"


def test_data_is_readable_after_logging_in_again(client, user):
    fill_household(client)
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"email": "johanna@example.com", "password": "hemligt123"})
    assert client.get("/api/notes?kind=note").json()["notes"][0]["text"] == "Hemlig anteckning"


def test_the_household_key_is_never_sent_to_the_browser(client, user):
    me = client.get("/api/auth/me").json()["user"]
    assert "dek" not in me and "key" not in str(me).lower()


def test_member_who_joined_with_invite_code_can_read(client, user):
    fill_household(client)
    code = client.get("/api/household").json()["invite_code"]
    client.post("/api/auth/logout")
    client.post("/api/auth/register", json={"name": "Tobbe", "email": "t@example.com",
                                            "password": "tobbe1234", "invite_code": code})
    assert client.get("/api/notes?kind=note").json()["notes"][0]["text"] == "Hemlig anteckning"
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"email": "t@example.com", "password": "tobbe1234"})
    assert client.get("/api/recipes").json()["recipes"][0]["name"] == "Hemlig lasagne"


def test_member_added_by_admin_can_read(client, user):
    fill_household(client)
    client.post("/api/users", json={"name": "Victoria", "email": "v@example.com", "password": "hemligt123"})
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"email": "v@example.com", "password": "hemligt123"})
    assert client.get("/api/events?start=2026-12-10&end=2026-12-10").json()["events"][0]["title"] == "Hemligt möte"


def test_member_joining_with_renewed_code_can_read(client, user):
    fill_household(client)
    code = client.post("/api/household/invite-code").json()["invite_code"]
    client.post("/api/auth/logout")
    client.post("/api/auth/register", json={"name": "Tobbe", "email": "t@example.com",
                                            "password": "tobbe1234", "invite_code": code})
    assert client.get("/api/shopping").json()["items"][0]["name"] == "Hemlig vara"


def test_invite_code_is_not_stored_in_plain_text(app, client, user):
    code = client.get("/api/household").json()["invite_code"]
    assert code.replace("-", "") not in all_stored_text(app).replace("-", "")


def test_stolen_session_row_is_useless_without_the_cookie(app, client, user):
    """The session table keeps the household key locked with the cookie's token, and only a hash of
    the token. Swapping in another cookie value must not give access."""
    client.cookies.set("fl_session", "gissad-token")
    assert client.get("/api/notes?kind=note").status_code == 401


def test_other_households_cannot_read_each_others_data(client, user):
    fill_household(client)
    client.post("/api/auth/logout")
    client.post("/api/auth/register", json={"name": "Främling", "email": "f@example.com",
                                            "password": "hemligt123", "household": "Annan"})
    assert client.get("/api/notes?kind=note").json()["notes"] == []
    assert client.get("/api/recipes").json()["recipes"] == []


def test_shared_recipe_is_readable_by_all_but_private_copy_is_encrypted(app, client, user):
    client.post("/api/recipes", json={"name": "Delad gryta", "ingredients": ["Delad lök"], "shared": True})
    assert "Delad gryta" in all_stored_text(app)  # shared on purpose: every user may read it
    client.post("/api/auth/logout")
    client.post("/api/auth/register", json={"name": "Främling", "email": "f@example.com",
                                            "password": "hemligt123", "household": "Annan"})
    bank = client.get("/api/recipebank?q=delad").json()["recipes"]
    assert bank[0]["author"] == "Johanna"
    copy = client.post(f"/api/recipebank/{bank[0]['id']}/save").json()
    stored = app.state.db.execute("SELECT name FROM recipes WHERE id = ?", (copy["id"],)).fetchone()["name"]
    assert stored.startswith("v1:")


def test_unsharing_encrypts_the_recipe_again(app, client, user):
    rid = client.post("/api/recipes", json={"name": "Snart privat", "shared": True}).json()["id"]
    client.put(f"/api/recipes/{rid}", json={"name": "Snart privat", "shared": False})
    assert "Snart privat" not in all_stored_text(app)
