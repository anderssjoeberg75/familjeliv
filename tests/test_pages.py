def test_index_page_is_served(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "Familjeliv" in r.text


def test_login_page_is_served(client):
    r = client.get("/login")
    assert r.status_code == 200
    assert 'id="login-form"' in r.text


def test_static_js_is_served(client):
    assert client.get("/static/lib/quicksort.js").status_code == 200


def test_pages_send_security_headers(client):
    r = client.get("/")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in r.headers["content-security-policy"]
