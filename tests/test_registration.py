import pytest
from werkzeug.security import check_password_hash


import database.db as db

VALID = {
    "name": "Asha Rao",
    "email": "asha@example.com",
    "password": "secret123",
    "confirm_password": "secret123",
}


def post_register(client, **overrides):
    return client.post("/register", data={**VALID, **overrides})


def user_count():
    conn = db.get_db()
    try:
        return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    finally:
        conn.close()


def test_register_page_renders(client):
    assert client.get("/register").status_code == 200


def get_user(email):
    conn = db.get_db()
    try:
        return conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    finally:
        conn.close()


def test_register_success_redirects_to_login(client):
    resp = post_register(client)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_register_stores_normalised_user_with_hash(client):
    post_register(client, name="  Asha   Rao ", email="  Asha@Example.COM ")
    row = get_user("asha@example.com")
    assert row is not None
    assert row["name"] == "Asha Rao"
    assert row["password_hash"] != "secret123"
    assert check_password_hash(row["password_hash"], "secret123")


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"name": ""}, "All fields are required."),
        ({"name": "   "}, "All fields are required."),
        ({"confirm_password": ""}, "All fields are required."),
        ({"name": "A"}, "Name must be between 2 and 100 characters."),
        ({"name": "A" * 101}, "Name must be between 2 and 100 characters."),
        ({"email": "asha.example.com"}, "Please enter a valid email address."),
        ({"email": "asha@example"}, "Please enter a valid email address."),
        ({"email": "as ha@example.com"}, "Please enter a valid email address."),
        ({"email": "a" * 250 + "@x.io"}, "Please enter a valid email address."),
        ({"password": "abc12", "confirm_password": "abc12"},
         "Password must be between 8 and 128 characters."),
        ({"password": "a1" * 65, "confirm_password": "a1" * 65},
         "Password must be between 8 and 128 characters."),
        ({"password": "abcdefgh", "confirm_password": "abcdefgh"},
         "Password must contain at least one letter and one number."),
        ({"password": "12345678", "confirm_password": "12345678"},
         "Password must contain at least one letter and one number."),
        ({"confirm_password": "secret124"}, "Passwords do not match."),
    ],
    ids=[
        "missing-name", "whitespace-name", "missing-confirm", "short-name",
        "long-name", "no-at", "no-dot-domain", "space-in-email", "long-email",
        "short-password", "long-password", "no-digit", "no-letter", "mismatch",
    ],
)
def test_register_validation_errors(client, overrides, message):
    resp = post_register(client, **overrides)
    assert resp.status_code == 400
    assert message in resp.get_data(as_text=True)
    assert user_count() == 1  # only the seed user


def test_validation_error_preserves_name_and_email(client):
    resp = post_register(client, confirm_password="secret124")
    body = resp.get_data(as_text=True)
    assert 'value="Asha Rao"' in body
    assert 'value="asha@example.com"' in body
    assert "secret12" not in body


def test_missing_form_field_is_validation_error(client):
    data = {k: v for k, v in VALID.items() if k != "confirm_password"}
    resp = client.post("/register", data=data)
    assert resp.status_code == 400
    assert "All fields are required." in resp.get_data(as_text=True)


def test_error_message_is_escaped(client):
    resp = post_register(client, name="<script>x</script>", confirm_password="nope1234")
    body = resp.get_data(as_text=True)
    assert "<script>x</script>" not in body
    assert "&lt;script&gt;" in body


DUPLICATE = "An account with that email already exists."


def test_duplicate_email_rejected(client):
    assert post_register(client).status_code == 302
    resp = post_register(client)
    assert resp.status_code == 400
    assert DUPLICATE in resp.get_data(as_text=True)
    assert user_count() == 2


def test_duplicate_email_case_and_whitespace_insensitive(client):
    assert post_register(client).status_code == 302
    resp = post_register(client, email="  ASHA@Example.com ")
    assert resp.status_code == 400
    assert DUPLICATE in resp.get_data(as_text=True)
    assert user_count() == 2


def test_seed_email_rejected(client):
    resp = post_register(client, email="demo@spendly.com")
    assert resp.status_code == 400
    assert DUPLICATE in resp.get_data(as_text=True)
    assert user_count() == 1
