import pytest


@pytest.mark.parametrize("kind", ["note", "idea", "message"])
def test_create_and_list_by_kind(client, user, kind):
    r = client.post("/api/notes", json={"kind": kind, "text": "Hylla i garaget"})
    assert r.status_code == 201
    notes = client.get(f"/api/notes?kind={kind}").json()["notes"]
    assert [n["text"] for n in notes] == ["Hylla i garaget"]
    assert notes[0]["author"] == "Johanna"


def test_unknown_kind_rejected(client, user):
    assert client.post("/api/notes", json={"kind": "spam", "text": "x"}).status_code == 422


def test_empty_text_rejected(client, user):
    assert client.post("/api/notes", json={"kind": "note", "text": "  "}).status_code == 422


def test_newest_first(client, user):
    client.post("/api/notes", json={"kind": "note", "text": "första"})
    client.post("/api/notes", json={"kind": "note", "text": "andra"})
    assert [n["text"] for n in client.get("/api/notes?kind=note").json()["notes"]] == ["andra", "första"]


def test_message_to_member_and_mark_done(client, user):
    nid = client.post("/api/notes", json={"kind": "message", "text": "Kolla däcken", "to": "Tobbe"}).json()["id"]
    n = client.get("/api/notes?kind=message").json()["notes"][0]
    assert n["to"] == "Tobbe" and n["done"] is False
    client.patch(f"/api/notes/{nid}", json={"done": True})
    assert client.get("/api/notes?kind=message").json()["notes"][0]["done"] is True


def test_delete_note(client, user):
    nid = client.post("/api/notes", json={"kind": "note", "text": "x"}).json()["id"]
    assert client.delete(f"/api/notes/{nid}").status_code == 204
    assert client.get("/api/notes?kind=note").json()["notes"] == []


def test_other_household_cannot_touch_notes(client, user):
    nid = client.post("/api/notes", json={"kind": "note", "text": "x"}).json()["id"]
    client.post("/api/auth/logout")
    client.post("/api/auth/register", json={"name": "X", "email": "x@example.com", "password": "hemligt123"})
    assert client.get("/api/notes?kind=note").json()["notes"] == []
    assert client.patch(f"/api/notes/{nid}", json={"done": True}).status_code == 404
    assert client.delete(f"/api/notes/{nid}").status_code == 404
