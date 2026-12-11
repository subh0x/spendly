"""Tests for Step 7: adding an expense from the profile (spec 07)."""
import re
import sys
from datetime import date
from pathlib import Path

import pytest

import database.db as db
from database.db import CATEGORIES
from database.queries import create_expense

TEMPLATES = Path(__file__).parent.parent / "templates"
DEMO = {"email": "demo@spendly.com", "password": "demo123"}
TODAY = date.today().isoformat()


def login(client, **overrides):
    return client.post("/login", data={**DEMO, **overrides})


# ---- Slice 1: show the form ----------------------------------------------- #

def test_add_expense_form_requires_login(client):
    r = client.get("/expenses/add")
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/login")


def test_add_expense_form_renders(client):
    login(client)
    r = client.get("/expenses/add")
    assert r.status_code == 200
    text = r.get_data(as_text=True)
    for category in CATEGORIES:
        assert f'<option value="{category}"' in text
    assert f'value="{TODAY}"' in text
    assert 'action="/expenses/add"' in text
    for field in ("amount", "category", "date", "description"):
        assert f'<label for="{field}"' in text


def test_profile_links_to_add_expense(client):
    login(client)
    assert 'href="/expenses/add"' in client.get("/profile").get_data(as_text=True)


def test_expense_form_template_has_no_inline_styles_or_hex():
    text = (TEMPLATES / "expense_form.html").read_text()
    assert 'style="' not in text
    assert re.search(r"#[0-9a-fA-F]{3,8}\b", text) is None


# ---- Slice 2: save a valid expense ---------------------------------------- #


def user_id(email):
    conn = db.get_db()
    try:
        return conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()["id"]
    finally:
        conn.close()


def expense_rows(uid=None):
    conn = db.get_db()
    try:
        sql, params = "SELECT * FROM expenses", ()
        if uid is not None:
            sql, params = sql + " WHERE user_id = ?", (uid,)
        return conn.execute(sql + " ORDER BY id", params).fetchall()
    finally:
        conn.close()


def register(client, email="second@example.com", name="Second User", password="secret123"):
    client.post("/register", data={
        "name": name, "email": email,
        "password": password, "confirm_password": password,
    })
    return {"email": email, "password": password}


def post_expense(client, **overrides):
    data = {"amount": "250", "category": "Food", "date": TODAY, "description": "Lunch"}
    data.update(overrides)
    return client.post("/expenses/add", data=data)


def test_create_expense_inserts_row(app):
    uid = user_id(DEMO["email"])
    new_id = create_expense(uid, 99.5, "Health", "2026-01-05", "Vitamins")
    row = next(r for r in expense_rows() if r["id"] == new_id)
    assert (row["user_id"], row["amount"], row["category"], row["date"], row["description"]) == (
        uid, 99.5, "Health", "2026-01-05", "Vitamins",
    )


def test_post_valid_expense_redirects_and_updates_profile(client):
    login(client)
    r = post_expense(client)
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/profile")
    text = client.get("/profile").get_data(as_text=True)
    assert "Lunch" in text
    assert "₹5,249.00" in text
    assert re.search(r'profile-stat-value">\s*9\s*<', text)


def test_blank_description_is_stored_as_null(client):
    login(client)
    post_expense(client, description="   ")
    assert expense_rows()[-1]["description"] is None


def test_description_whitespace_is_collapsed(client):
    login(client)
    post_expense(client, description="  Team   lunch  ")
    assert expense_rows()[-1]["description"] == "Team lunch"


def test_form_user_id_is_ignored(client):
    register(client)
    other_id = user_id("second@example.com")
    login(client)
    post_expense(client, user_id=str(other_id))
    assert expense_rows()[-1]["user_id"] == user_id(DEMO["email"])
    assert expense_rows(other_id) == []


def test_expense_is_only_visible_to_its_owner(client):
    second = register(client)
    login(client, **second)
    post_expense(client, description="Secret purchase")
    assert "Secret purchase" in client.get("/profile").get_data(as_text=True)
    client.get("/logout")
    login(client)
    assert "Secret purchase" not in client.get("/profile").get_data(as_text=True)


# ---- Slice 3: validation errors ------------------------------------------- #

REQUIRED = "Amount, category and date are required."
BAD_AMOUNT = "Please enter an amount between ₹0.01 and ₹1,00,00,000."


@pytest.mark.parametrize("overrides, message", [
    ({"amount": ""}, REQUIRED),
    ({"category": ""}, REQUIRED),
    ({"date": ""}, REQUIRED),
    ({"amount": "abc"}, BAD_AMOUNT),
    ({"amount": "0"}, BAD_AMOUNT),
    ({"amount": "-5"}, BAD_AMOUNT),
    ({"amount": "nan"}, BAD_AMOUNT),
    ({"amount": "inf"}, BAD_AMOUNT),
    ({"amount": "1e400"}, BAD_AMOUNT),
    ({"amount": "10000001"}, BAD_AMOUNT),
    ({"amount": "0.001"}, BAD_AMOUNT),
    ({"category": "Groceries"}, "Please choose a valid category."),
    ({"date": "2026-13-01"}, "Please enter a valid date."),
    ({"date": "not-a-date"}, "Please enter a valid date."),
    ({"description": "x" * 201}, "Description must be 200 characters or fewer."),
])
def test_invalid_expense_is_rejected(client, overrides, message):
    login(client)
    before = len(expense_rows())
    r = post_expense(client, **overrides)
    assert r.status_code == 400
    assert message in r.get_data(as_text=True)
    assert len(expense_rows()) == before


def test_boundary_amounts_are_accepted(client):
    login(client)
    assert post_expense(client, amount="0.01").status_code == 302
    assert post_expense(client, amount="10000000").status_code == 302
    assert post_expense(client, description="x" * 200).status_code == 302


def test_amount_is_rounded_to_paise(client):
    login(client)
    post_expense(client, amount="12.3456")
    assert expense_rows()[-1]["amount"] == 12.35


def test_error_keeps_submitted_values(client):
    login(client)
    text = post_expense(client, amount="abc", category="Bills", description="Water bill").get_data(as_text=True)
    assert 'role="alert"' in text
    assert 'value="Water bill"' in text
    assert '<option value="Bills" selected>' in text
    assert f'value="{TODAY}"' in text


def test_post_requires_login(client):
    before = len(expense_rows())
    r = post_expense(client)
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/login")
    assert len(expense_rows()) == before


# ---- Slice 4: works with the date filter ---------------------------------- #

def test_back_dated_expense_is_picked_up_by_date_filter(client):
    login(client)
    past = date.today().replace(year=date.today().year - 1, month=6, day=15).isoformat()
    post_expense(client, date=past, description="Old purchase")

    text = client.get(f"/profile?from={past}&to={past}").get_data(as_text=True)
    assert "Old purchase" in text
    assert "₹250.00" in text

    first = date.today().replace(day=1).isoformat()
    text = client.get(f"/profile?from={first}&to={date.today().isoformat()}").get_data(as_text=True)
    assert "Old purchase" not in text


def test_date_is_stored_in_canonical_iso_form(client):
    login(client)
    post_expense(client, date="2026-12-01")
    assert expense_rows()[-1]["date"] == "2026-12-01"


@pytest.mark.skipif(sys.version_info < (3, 11), reason="fromisoformat accepts compact dates from 3.11")
def test_compact_date_is_stored_in_canonical_iso_form(client):
    login(client)
    post_expense(client, date="20261202")
    assert expense_rows()[-1]["date"] == "2026-12-02"


# ---- Slice 6: session cookie ---------------------------------------------- #

def test_session_cookie_is_samesite_lax(client):
    assert client.application.config["SESSION_COOKIE_SAMESITE"] == "Lax"
    r = login(client)
    assert "SameSite=Lax" in r.headers["Set-Cookie"]
