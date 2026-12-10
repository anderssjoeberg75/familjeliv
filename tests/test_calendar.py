"""The family's own calendar: repeating events, single-occurrence skips, end time, place,
and a colour per family member."""


def evs(client, a="2026-12-01", b="2026-12-31"):
    return client.get(f"/api/events?start={a}&end={b}").json()["events"]


def test_weekly_event_appears_every_week(client, user):
    client.post("/api/events", json={"title": "Gympa", "date": "2026-12-03", "repeat": "weekly", "who": "Victoria"})
    assert [e["date"] for e in evs(client)] == ["2026-12-03", "2026-12-10", "2026-12-17", "2026-12-24", "2026-12-31"]
    assert all(e["recurring"] for e in evs(client))


def test_single_event_is_not_recurring(client, user):
    client.post("/api/events", json={"title": "Tandläkare", "date": "2026-12-03"})
    assert evs(client)[0]["recurring"] is False
    assert evs(client)[0]["repeat"] == "none"


def test_repeat_until(client, user):
    client.post("/api/events", json={"title": "Simskola", "date": "2026-12-01", "repeat": "weekly",
                                     "repeat_until": "2026-12-15"})
    assert [e["date"] for e in evs(client)] == ["2026-12-01", "2026-12-08", "2026-12-15"]


def test_repeat_until_before_start_rejected(client, user):
    r = client.post("/api/events", json={"title": "X", "date": "2026-12-10", "repeat": "weekly",
                                         "repeat_until": "2026-12-01"})
    assert r.status_code == 422


def test_skip_one_occurrence(client, user):
    eid = client.post("/api/events", json={"title": "Gympa", "date": "2026-12-03", "repeat": "weekly"}).json()["id"]
    assert client.post(f"/api/events/{eid}/skip", json={"date": "2026-12-24"}).status_code == 204
    assert "2026-12-24" not in [e["date"] for e in evs(client)]
    assert len(evs(client)) == 4


def test_skip_date_must_be_an_occurrence(client, user):
    eid = client.post("/api/events", json={"title": "Gympa", "date": "2026-12-03", "repeat": "weekly"}).json()["id"]
    assert client.post(f"/api/events/{eid}/skip", json={"date": "2026-12-25"}).status_code == 422


def test_yearly_birthday_shows_every_year(client, user):
    client.post("/api/events", json={"title": "Sickan fyller år", "date": "2015-12-18", "repeat": "yearly"})
    assert [e["date"] for e in evs(client, "2027-12-01", "2027-12-31")] == ["2027-12-18"]


def test_end_time_and_place(client, user):
    client.post("/api/events", json={"title": "Julbord", "date": "2026-12-12", "time": "18:00",
                                     "end_time": "22:00", "place": "Farmor"})
    e = evs(client)[0]
    assert e["end_time"] == "22:00" and e["place"] == "Farmor"


def test_end_time_before_start_rejected(client, user):
    r = client.post("/api/events", json={"title": "X", "date": "2026-12-12", "time": "18:00", "end_time": "17:00"})
    assert r.status_code == 422


def test_multi_day_event_shows_on_each_day(client, user):
    client.post("/api/events", json={"title": "Fjällen", "date": "2026-12-27", "end_date": "2026-12-29"})
    shown = evs(client)
    assert [e["date"] for e in shown] == ["2026-12-27", "2026-12-28", "2026-12-29"]
    assert shown[1]["start_date"] == "2026-12-27"


def test_multi_day_event_starting_before_range_is_shown(client, user):
    client.post("/api/events", json={"title": "Jullov", "date": "2026-12-19", "end_date": "2027-01-06"})
    assert [e["date"] for e in evs(client, "2027-01-05", "2027-01-10")] == ["2027-01-05", "2027-01-06"]


def test_event_list_is_sorted_across_series(client, user):
    client.post("/api/events", json={"title": "B", "date": "2026-12-03", "repeat": "weekly", "time": "17:00"})
    client.post("/api/events", json={"title": "A", "date": "2026-12-10", "time": "08:00"})
    shown = evs(client, "2026-12-10", "2026-12-10")
    assert [e["title"] for e in shown] == ["A", "B"]


def test_members_get_distinct_colours(client, user):
    client.post("/api/users", json={"name": "Tobbe", "email": "t@example.com", "password": "hemligt123"})
    users = client.get("/api/users").json()["users"]
    colours = [u["color"] for u in users]
    assert all(c.startswith("#") for c in colours)
    assert len(set(colours)) == 2


def test_member_can_change_own_colour(client, user):
    r = client.patch("/api/users/me", json={"color": "#22E5C7"})
    assert r.status_code == 200
    assert client.get("/api/users").json()["users"][0]["color"] == "#22E5C7"


def test_invalid_colour_rejected(client, user):
    assert client.patch("/api/users/me", json={"color": "red; background:url(x)"}).status_code == 422


def test_daily_event_cannot_span_several_days(client, user):
    """#15: daglig upprepning med slutdatum gav överlappande tillfällen och kvadratisk tid."""
    r = client.post("/api/events", json={"title": "x", "date": "2026-01-01", "end_date": "2026-01-03",
                                         "repeat": "daily"})
    assert r.status_code == 422
    assert "nästa börjar" in r.text


def test_weekly_occurrence_must_end_before_next_week(client, user):
    """#15: 7 dagar lång veckohändelse överlappar nästa tillfälle; 6 dagar går bra."""
    bad = {"title": "Läger", "date": "2026-12-01", "end_date": "2026-12-08", "repeat": "weekly"}
    assert client.post("/api/events", json=bad).status_code == 422
    assert client.post("/api/events", json={**bad, "end_date": "2026-12-07"}).status_code == 201


def test_single_event_at_most_a_year_long(client, user):
    """#15: en händelse får vara högst ett år lång."""
    r = client.post("/api/events", json={"title": "x", "date": "2020-01-01", "end_date": "2026-01-01"})
    assert r.status_code == 422
    assert "ett år" in r.text
    assert client.post("/api/events", json={"title": "x", "date": "2026-01-01",
                                            "end_date": "2027-01-01"}).status_code == 201


def test_overlapping_old_series_is_listed_once_per_day_and_quickly(client, user, app):
    """#15: gammal data som bryter mot regeln (lagd direkt i databasen) ska ge högst en post per
    händelse och dag, och inte ta kvadratisk tid."""
    import time
    eid = client.post("/api/events", json={"title": "x", "date": "2018-01-01", "repeat": "daily"}).json()["id"]
    app.state.db.execute("UPDATE events SET end_date = '2026-01-01' WHERE id = ?", (eid,))
    t0 = time.perf_counter()
    days = [e["date"] for e in evs(client, "2026-12-01", "2026-12-02")]
    assert time.perf_counter() - t0 < 1.0
    assert days == ["2026-12-01", "2026-12-02"]


# --- #21: borttagna tillfällen låg kvar och dolde dagar när serien ändrades ---

def _gympa_with_skip(client):
    eid = client.post("/api/events", json={"title": "gympa", "date": "2026-12-03", "repeat": "weekly"}).json()["id"]
    assert client.post(f"/api/events/{eid}/skip", json={"date": "2026-12-17"}).status_code == 204
    return eid


def test_changing_repeat_restores_skipped_days(client, user):
    """#21: efter byte till daglig upprepning saknades den överhoppade 17 december."""
    eid = _gympa_with_skip(client)
    client.put(f"/api/events/{eid}", json={"title": "gympa", "date": "2026-12-03", "repeat": "daily"})
    assert [e["date"] for e in evs(client, "2026-12-15", "2026-12-19")] == [
        "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18", "2026-12-19"]


def test_changing_only_title_keeps_skip(client, user):
    eid = _gympa_with_skip(client)
    client.put(f"/api/events/{eid}", json={"title": "Gympa i hallen", "date": "2026-12-03", "repeat": "weekly",
                                           "time": "18:00", "repeat_until": "2027-06-01"})
    assert "2026-12-17" not in [e["date"] for e in evs(client)]


def test_repeat_none_and_back_gives_every_thursday(client, user):
    eid = _gympa_with_skip(client)
    client.put(f"/api/events/{eid}", json={"title": "gympa", "date": "2026-12-03"})
    client.put(f"/api/events/{eid}", json={"title": "gympa", "date": "2026-12-03", "repeat": "weekly"})
    assert [e["date"] for e in evs(client)] == ["2026-12-03", "2026-12-10", "2026-12-17", "2026-12-24", "2026-12-31"]


def test_moving_the_start_date_restores_skipped_days(client, user):
    eid = _gympa_with_skip(client)
    client.put(f"/api/events/{eid}", json={"title": "gympa", "date": "2026-12-10", "repeat": "weekly"})
    assert "2026-12-17" in [e["date"] for e in evs(client)]
