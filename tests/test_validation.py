"""Bugg #12: namn och titlar som bara bestod av mellanslag godkändes och sparades tomma,
eftersom längden kontrollerades före .strip()."""
import pytest


def test_register_blank_name_is_rejected(client):
    r = client.post("/api/auth/register", json={"name": "   ", "email": "a@example.com", "password": "hemligt123"})
    assert r.status_code == 422


def test_register_blank_household_is_rejected(client):
    r = client.post("/api/auth/register", json={"name": "Anna", "email": "a@example.com",
                                                "password": "hemligt123", "household": "   "})
    assert r.status_code == 422


def test_add_member_blank_name_is_rejected(client, user):
    r = client.post("/api/users", json={"name": "  ", "email": "b@example.com", "password": "hemligt123"})
    assert r.status_code == 422


def test_rename_household_blank_is_rejected(client, user):
    assert client.patch("/api/household", json={"name": "   "}).status_code == 422


def test_create_recipe_blank_name_is_rejected(client, user):
    assert client.post("/api/recipes", json={"name": "   "}).status_code == 422


def test_create_event_blank_title_is_rejected(client, user):
    assert client.post("/api/events", json={"title": "  ", "date": "2026-12-10"}).status_code == 422


@pytest.mark.parametrize("path,body,field,expected", [
    ("/api/recipes", {"name": "  Tacos  "}, "name", "Tacos"),
    ("/api/events", {"title": "  Gympa ", "date": "2026-12-10"}, "title", "Gympa"),
])
def test_values_are_still_trimmed(client, user, path, body, field, expected):
    assert client.post(path, json=body).json()[field] == expected


def test_overlong_ingredient_is_rejected(client, user):
    """#22: en enskild ingrediens hade ingen längdgräns (bara hela kroppen, 1 MiB)."""
    r = client.post("/api/recipes", json={"name": "X", "ingredients": ["a" * 201]})
    assert r.status_code == 422
    assert client.post("/api/recipes", json={"name": "X", "ingredients": ["a" * 200]}).status_code == 201


def test_overlong_tag_is_rejected(client, user):
    """#22: långa taggar förstörde tagg-knapparna i receptbanken för alla."""
    assert client.post("/api/recipes", json={"name": "X", "tags": ["t" * 41]}).status_code == 422
    assert client.post("/api/recipes", json={"name": "X", "tags": ["t" * 40]}).status_code == 201
