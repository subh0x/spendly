import pytest

import database.db as db

DEMO = {"email": "demo@spendly.com", "password": "demo123"}
NEW_USER = {
    "name": "Asha Rao",
    "email": "asha@example.com",
    "password": "secret123",
    "confirm_password": "secret123",
}


def login(client, **overrides):
    return client.post("/login", data={**DEMO, **overrides})


def user_id_for(email):
    conn = db.get_db()
    try:
        return conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()["id"]
    finally:
        conn.close()


def user_count():
    conn = db.get_db()
    try:
        return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    finally:
        conn.close()


def session_user_id(client):
    with client.session_transaction() as s:
        return s.get("user_id")


# ---- Slice 1: happy path and session ------------------------------------- #

def test_login_page_renders(client):
    resp = client.get("/login")
    assert resp.status_code == 200
    assert 'action="/login"' in resp.get_data(as_text=True)


def test_login_success_redirects_to_profile(client):
    resp = login(client)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")


def test_login_sets_session_user_id(client):
    login(client)
    assert session_user_id(client) == user_id_for("demo@spendly.com")


def test_login_registered_user_email_normalised(client):
    assert client.post("/register", data=NEW_USER).status_code == 302
    resp = login(client, email="  ASHA@Example.com ", password="secret123")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")
    assert session_user_id(client) == user_id_for("asha@example.com")


def test_login_clears_previous_session(client):
    with client.session_transaction() as s:
        s["stale"] = "x"
    login(client)
    with client.session_transaction() as s:
        assert dict(s) == {"user_id": user_id_for("demo@spendly.com")}


# ---- Slice 2: invalid credentials ---------------------------------------- #

@pytest.mark.parametrize(
    "overrides",
    [
        {"password": "wrong-pass1"},
        {"email": "nobody@example.com"},
        {"email": ""},
        {"password": ""},
        {"password": "DEMO123"},
    ],
    ids=["wrong-password", "unknown-email", "empty-email", "empty-password", "password-case"],
)
def test_login_invalid_credentials(client, overrides):
    resp = login(client, **overrides)
    assert resp.status_code == 401
    assert "Invalid email or password." in resp.get_data(as_text=True)
    assert session_user_id(client) is None


def test_login_error_preserves_email_not_password(client):
    html = login(client, password="wrong-pass1").get_data(as_text=True)
    assert 'value="demo@spendly.com"' in html
    assert "wrong-pass1" not in html


def test_login_missing_form_fields(client):
    resp = client.post("/login", data={})
    assert resp.status_code == 401
    assert "Invalid email or password." in resp.get_data(as_text=True)


# ---- Slice 3: logout ----------------------------------------------------- #

def test_logout_clears_session_and_redirects(client):
    login(client)
    resp = client.get("/logout")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")
    assert session_user_id(client) is None


def test_logout_when_logged_out(client):
    resp = client.get("/logout")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")


# ---- Slice 4: session-aware navbar --------------------------------------- #

def test_navbar_logged_out(client):
    html = client.get("/").get_data(as_text=True)
    assert "Sign in" in html and "Get started" in html
    assert "Sign out" not in html and 'href="/logout"' not in html


def test_navbar_logged_in(client):
    login(client)
    html = client.get("/").get_data(as_text=True)
    assert 'href="/logout"' in html and "Sign out" in html
    assert "Get started" not in html


def test_navbar_after_logout(client):
    login(client)
    client.get("/logout")
    html = client.get("/").get_data(as_text=True)
    assert "Get started" in html and "Sign out" not in html


# ---- Slice 5: logged-in users skip the auth pages ------------------------ #

@pytest.mark.parametrize("path", ["/login", "/register"])
def test_logged_in_user_redirected_from_auth_pages(client, path):
    login(client)
    resp = client.get(path)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")


def test_logged_in_user_register_post_creates_nothing(client):
    login(client)
    before = user_count()
    resp = client.post("/register", data=NEW_USER)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")
    assert user_count() == before
