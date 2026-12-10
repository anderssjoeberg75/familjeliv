"""Households and the logins linked to them: the first person creates the household and becomes
its admin; the others create their own login with the household's invite code."""


def household(client):
    return client.get("/api/household").json()


def logout(client):
    client.post("/api/auth/logout")


def join(client, code, name="Tobbe", email="tobbe@example.com"):
    return client.post("/api/auth/register", json={"name": name, "email": email,
                                                   "password": "hemligt123", "invite_code": code})


def login(client, email, password="hemligt123"):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_creator_is_admin_of_new_household(client, user):
    h = household(client)
    assert h["name"] == "Familjen Svensson"
    assert h["role"] == "admin"
    # Changed with encryption: the code is a 4-character household id + a 10-character secret
    # that unlocks the household key, e.g. "K7PQ-M3XRT9WZAB".
    assert len(h["invite_code"]) == 15 and h["invite_code"][4] == "-"
    assert [m["name"] for m in h["members"]] == ["Johanna"]
    assert h["members"][0]["role"] == "admin"


def test_me_includes_household_and_role(client, user):
    me = client.get("/api/auth/me").json()["user"]
    assert me["household_name"] == "Familjen Svensson"
    assert me["role"] == "admin"


def test_join_household_with_invite_code(client, user):
    code = household(client)["invite_code"]
    logout(client)
    r = join(client, code)
    assert r.status_code == 201
    assert r.json()["user"]["household_id"] == user["user"]["household_id"]
    h = household(client)
    assert h["role"] == "member"
    assert [m["name"] for m in h["members"]] == ["Johanna", "Tobbe"]


def test_joined_member_shares_household_data(client, user):
    client.post("/api/shopping", json={"name": "Mjölk"})
    code = household(client)["invite_code"]
    logout(client)
    join(client, code)
    assert [i["name"] for i in client.get("/api/shopping").json()["items"]] == ["Mjölk"]


def test_invite_code_ignores_case_and_spaces(client, user):
    code = household(client)["invite_code"]
    logout(client)
    assert join(client, f"  {code.lower()} ").status_code == 201


def test_wrong_invite_code_rejected_and_no_user_created(client, user):
    logout(client)
    r = join(client, "FELKOD99")
    assert r.status_code == 422
    assert login(client, "tobbe@example.com").status_code == 401


def test_admin_can_create_new_invite_code_and_old_stops_working(client, user):
    old = household(client)["invite_code"]
    r = client.post("/api/household/invite-code")
    assert r.status_code == 200
    new = r.json()["invite_code"]
    assert new != old
    logout(client)
    assert join(client, old).status_code == 422
    assert join(client, new).status_code == 201


def test_member_cannot_create_new_invite_code(client, user):
    code = household(client)["invite_code"]
    logout(client)
    join(client, code)
    assert client.post("/api/household/invite-code").status_code == 403


def test_admin_can_rename_household(client, user):
    assert client.patch("/api/household", json={"name": "Svenssons"}).status_code == 200
    assert household(client)["name"] == "Svenssons"


def test_member_cannot_rename_household(client, user):
    code = household(client)["invite_code"]
    logout(client)
    join(client, code)
    assert client.patch("/api/household", json={"name": "Kapat"}).status_code == 403


def test_admin_adds_member_directly(client, user):
    r = client.post("/api/users", json={"name": "Victoria", "email": "v@example.com", "password": "hemligt123"})
    assert r.status_code == 201
    assert r.json()["user"]["role"] == "member"


def test_member_cannot_add_members_directly(client, user):
    code = household(client)["invite_code"]
    logout(client)
    join(client, code)
    r = client.post("/api/users", json={"name": "X", "email": "x@example.com", "password": "hemligt123"})
    assert r.status_code == 403


def test_admin_removes_member_and_their_login_stops_working(client, user):
    code = household(client)["invite_code"]
    logout(client)
    join(client, code)
    tobbe_id = client.get("/api/auth/me").json()["user"]["id"]
    logout(client)
    login(client, "johanna@example.com")
    assert client.delete(f"/api/household/members/{tobbe_id}").status_code == 204
    assert [m["name"] for m in household(client)["members"]] == ["Johanna"]
    logout(client)
    assert login(client, "tobbe@example.com").status_code == 401


def test_removed_members_notes_are_kept(client, user):
    code = household(client)["invite_code"]
    logout(client)
    join(client, code)
    tobbe_id = client.get("/api/auth/me").json()["user"]["id"]
    client.post("/api/notes", json={"kind": "idea", "text": "Hylla i garaget"})
    logout(client)
    login(client, "johanna@example.com")
    client.delete(f"/api/household/members/{tobbe_id}")
    assert [n["text"] for n in client.get("/api/notes?kind=idea").json()["notes"]] == ["Hylla i garaget"]


def test_admin_cannot_remove_self(client, user):
    me = client.get("/api/auth/me").json()["user"]["id"]
    assert client.delete(f"/api/household/members/{me}").status_code == 422


def test_member_cannot_remove_others(client, user):
    code = household(client)["invite_code"]
    logout(client)
    join(client, code)
    assert client.delete(f"/api/household/members/{user['user']['id']}").status_code == 403


def test_cannot_remove_member_of_other_household(client, user):
    logout(client)
    client.post("/api/auth/register", json={"name": "Främling", "email": "f@example.com",
                                            "password": "hemligt123", "household": "Annan"})
    assert client.delete(f"/api/household/members/{user['user']['id']}").status_code == 404


def test_admin_can_make_member_admin(client, user):
    code = household(client)["invite_code"]
    logout(client)
    join(client, code)
    tobbe_id = client.get("/api/auth/me").json()["user"]["id"]
    logout(client)
    login(client, "johanna@example.com")
    r = client.patch(f"/api/household/members/{tobbe_id}", json={"role": "admin"})
    assert r.status_code == 200
    assert {m["name"]: m["role"] for m in household(client)["members"]}["Tobbe"] == "admin"


def test_last_admin_cannot_step_down(client, user):
    me = client.get("/api/auth/me").json()["user"]["id"]
    assert client.patch(f"/api/household/members/{me}", json={"role": "member"}).status_code == 422


def test_households_do_not_share_invite_codes(client, user):
    first = household(client)["invite_code"]
    logout(client)
    client.post("/api/auth/register", json={"name": "B", "email": "b@example.com",
                                            "password": "hemligt123", "household": "Andra"})
    assert household(client)["invite_code"] != first


def test_household_requires_login(client):
    assert client.get("/api/household").status_code == 401


def test_removed_member_cannot_rejoin_with_old_invite_code(client, user):
    """Bugg #1: inbjudningskoden byttes inte när en medlem togs bort, så den borttagna personen
    kunde registrera sig igen med koden och läsa all hushållets data."""
    code = household(client)["invite_code"]
    from fastapi.testclient import TestClient
    other = TestClient(client.app)
    tobbe_id = join(other, code).json()["user"]["id"]
    assert client.delete(f"/api/household/members/{tobbe_id}").status_code == 204
    again = TestClient(client.app)
    r = join(again, code, email="tobbe2@example.com")
    assert r.status_code == 422
    assert again.get("/api/shopping").status_code == 401


def test_removing_member_renews_invite_code(client, user):
    """Bugg #1: efter borttagning ska admin se en ny kod som fungerar."""
    code = household(client)["invite_code"]
    from fastapi.testclient import TestClient
    tobbe_id = join(TestClient(client.app), code).json()["user"]["id"]
    client.delete(f"/api/household/members/{tobbe_id}")
    new = household(client)["invite_code"]
    assert new != code
    assert join(TestClient(client.app), new, email="sickan@example.com").status_code == 201


def test_member_does_not_see_invite_code(client, user):
    """Bugg #1: alla medlemmar såg inbjudningskoden; nu bara administratörer."""
    code = household(client)["invite_code"]
    from fastapi.testclient import TestClient
    member = TestClient(client.app)
    join(member, code)
    assert household(member)["invite_code"] is None
    assert household(client)["invite_code"] == code
