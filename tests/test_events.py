def test_create_event_and_list_range(client, user):
    r = client.post("/api/events", json={"title": "Lucia i skolan", "date": "2026-12-11", "time": "10:00"})
    assert r.status_code == 201
    client.post("/api/events", json={"title": "Jullov", "date": "2026-12-19"})
    evs = client.get("/api/events?start=2026-12-07&end=2026-12-13").json()["events"]
    assert [e["title"] for e in evs] == ["Lucia i skolan"]
    assert evs[0]["time"] == "10:00"


def test_events_sorted_by_date_then_time_all_day_first(client, user):
    client.post("/api/events", json={"title": "B", "date": "2026-12-08", "time": "15:00"})
    client.post("/api/events", json={"title": "A", "date": "2026-12-08"})
    client.post("/api/events", json={"title": "C", "date": "2026-12-08", "time": "09:30"})
    evs = client.get("/api/events?start=2026-12-08&end=2026-12-08").json()["events"]
    assert [e["title"] for e in evs] == ["A", "C", "B"]


def test_event_can_be_assigned_to_member(client, user):
    r = client.post("/api/events", json={"title": "Gympa", "date": "2026-12-10", "who": "Victoria"})
    assert r.json()["who"] == "Victoria"


def test_invalid_time_rejected(client, user):
    r = client.post("/api/events", json={"title": "X", "date": "2026-12-10", "time": "25:99"})
    assert r.status_code == 422


def test_update_and_delete_event(client, user):
    eid = client.post("/api/events", json={"title": "Dyk", "date": "2026-12-15"}).json()["id"]
    client.put(f"/api/events/{eid}", json={"title": "Sickan dyk", "date": "2026-12-18"})
    evs = client.get("/api/events?start=2026-12-01&end=2026-12-31").json()["events"]
    assert evs[0]["title"] == "Sickan dyk" and evs[0]["date"] == "2026-12-18"
    assert client.delete(f"/api/events/{eid}").status_code == 204
    assert client.get("/api/events?start=2026-12-01&end=2026-12-31").json()["events"] == []


def test_other_household_cannot_see_or_edit_events(client, user):
    eid = client.post("/api/events", json={"title": "Privat", "date": "2026-12-15"}).json()["id"]
    client.post("/api/auth/logout")
    client.post("/api/auth/register", json={"name": "X", "email": "x@example.com", "password": "hemligt123"})
    assert client.get("/api/events?start=2026-12-01&end=2026-12-31").json()["events"] == []
    assert client.delete(f"/api/events/{eid}").status_code == 404


def test_events_require_login(client):
    assert client.get("/api/events?start=2026-12-01&end=2026-12-31").status_code == 401


def test_list_events_far_past_range_is_422(client, user):
    """Bugg #8: start=0001-01-01 gav OverflowError (500) i s - timedelta(days=366)."""
    assert client.get("/api/events?start=0001-01-01&end=0001-01-02").status_code == 422


def test_create_event_outside_allowed_years_is_rejected(client, user):
    """Bugg #8: en daglig händelse år 9999 kraschade kalendervyn för hela hushållet."""
    for field in ({"date": "9999-12-30"}, {"date": "2026-12-10", "end_date": "9999-01-01"},
                  {"date": "2026-12-10", "repeat": "daily", "repeat_until": "9999-01-01"}):
        r = client.post("/api/events", json={"title": "x", **field})
        assert r.status_code == 422, field
