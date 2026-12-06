import re
from datetime import date
from pathlib import Path

DEMO = {"email": "demo@spendly.com", "password": "demo123"}


def login(client, **overrides):
    return client.post("/login", data={**DEMO, **overrides})


# ---- Slice 1: protect /profile ------------------------------------------- #

def test_profile_requires_login(client):
    r = client.get("/profile")
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/login")


def test_profile_ok_when_logged_in(client):
    login(client)
    assert client.get("/profile").status_code == 200


# ---- Slice 2: user info card ---------------------------------------------- #

def test_profile_shows_user_card(client):
    login(client)
    text = client.get("/profile").get_data(as_text=True)
    for expected in ("Demo User", "demo@spendly.com", "DU", "Member since"):
        assert expected in text


def test_profile_template_has_no_inline_styles_or_hex():
    text = (Path(__file__).parent.parent / "templates" / "profile.html").read_text()
    assert 'style="' not in text
    assert re.search(r"#[0-9a-fA-F]{3,8}\b", text) is None


# ---- Slice 3: summary stats ----------------------------------------------- #

def test_profile_shows_stats(client):
    login(client)
    text = client.get("/profile").get_data(as_text=True)
    assert "₹4,999.00" in text
    assert "Transactions" in text
    assert "Shopping" in text


def test_inr_filter(app):
    from app import inr

    assert inr(1899) == "₹1,899.00"
    assert inr(0) == "₹0.00"
    assert inr(1234567.5) == "₹1,234,567.50"


# ---- Slice 4: transaction table ------------------------------------------- #

def test_profile_transaction_table(client):
    login(client)
    text = client.get("/profile").get_data(as_text=True)
    assert text.count('<span class="profile-badge') == 8
    assert date.today().replace(day=22).strftime("%d %b %Y") in text
    assert text.index("Gift wrapping") < text.index("Groceries")


def test_profile_badges_use_category_classes(client):
    login(client)
    text = client.get("/profile").get_data(as_text=True)
    assert "profile-badge cat-shopping" in text
    assert "profile-badge cat-food" in text


def test_date_short_filter(app):
    from app import date_short

    assert date_short("2026-12-02") == "02 Dec 2026"


# ---- Slice 5: category breakdown ------------------------------------------ #

def test_profile_category_breakdown(client):
    login(client)
    text = client.get("/profile").get_data(as_text=True)
    assert text.count('<progress class="profile-bar"') == 7
    assert 'value="38"' in text
    cats = text[text.index("profile-cats"):]
    assert cats.index("Shopping") < cats.index("Bills") < cats.index("Transport")


# ---- Slice 6: navbar username --------------------------------------------- #

def test_navbar_shows_username(client):
    login(client)
    text = client.get("/").get_data(as_text=True)
    assert 'class="nav-user"' in text
    assert "Demo User" in text
    assert 'href="/logout"' in text


def test_navbar_username_is_real_user(client):
    client.post("/register", data={
        "name": "Asha Rao",
        "email": "asha@example.com",
        "password": "secret123",
        "confirm_password": "secret123",
    })
    login(client, email="asha@example.com", password="secret123")
    text = client.get("/").get_data(as_text=True)
    assert '<a href="/profile" class="nav-user">Asha Rao</a>' in text


def test_navbar_no_username_logged_out(client):
    assert "nav-user" not in client.get("/").get_data(as_text=True)
