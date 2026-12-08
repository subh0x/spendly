import calendar
import re
from datetime import date, timedelta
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


# ---- Step 6: date filter -------------------------------------------------- #

def iso(n):
    return date.today().replace(day=n).isoformat()


def test_profile_filter_full_range(client):
    login(client)
    r = client.get(f"/profile?from={iso(1)}&to={iso(10)}")
    text = r.get_data(as_text=True)
    assert r.status_code == 200
    assert "₹2,120.00" in text and "₹4,999.00" not in text
    assert "New shoes" not in text
    assert f'value="{iso(1)}"' in text and f'value="{iso(10)}"' in text
    assert "Showing" in text


def test_profile_filter_from_only(client):
    login(client)
    text = client.get(f"/profile?from={iso(16)}").get_data(as_text=True)
    assert "₹480.00" in text and "From " in text


def test_profile_filter_to_only(client):
    login(client)
    text = client.get(f"/profile?to={iso(5)}").get_data(as_text=True)
    assert "₹570.00" in text and "Up to " in text


def test_profile_filter_empty_params_is_all_time(client):
    login(client)
    r = client.get("/profile?from=&to=")
    assert r.status_code == 200 and "₹4,999.00" in r.get_data(as_text=True)


def test_profile_filter_invalid_date(client):
    login(client)
    r = client.get("/profile?from=not-a-date")
    text = r.get_data(as_text=True)
    assert r.status_code == 400
    assert "Please enter valid dates." in text and "₹4,999.00" in text


def test_profile_filter_impossible_date(client):
    login(client)
    assert client.get("/profile?from=2026-13-01").status_code == 400


def test_profile_filter_reversed_range(client):
    login(client)
    r = client.get(f"/profile?from={iso(10)}&to={iso(1)}")
    assert r.status_code == 400
    assert "Start date must be on or before end date." in r.get_data(as_text=True)


def test_parse_date_range_normalises(app):
    from app import parse_date_range

    start, end, error = parse_date_range({"from": "20261201", "to": " 2026-12-10 "})
    assert (start.isoformat(), end.isoformat(), error) == ("2026-12-01", "2026-12-10", None)


def test_profile_filter_empty_period(client):
    login(client)
    text = client.get("/profile?from=2000-01-01&to=2000-12-31").get_data(as_text=True)
    assert "No expenses in this period." in text
    assert "No spending in this period." in text
    assert "₹0.00" in text and "No expenses yet." not in text


def month_bounds():
    t = date.today()
    last = calendar.monthrange(t.year, t.month)[1]
    return t.replace(day=1).isoformat(), t.replace(day=last).isoformat()


def test_profile_presets_links(client):
    login(client)
    text = client.get("/profile").get_data(as_text=True)
    lo, hi = month_bounds()
    today = date.today()
    assert f"from={lo}&amp;to={hi}" in text
    assert f"from={(today - timedelta(days=29)).isoformat()}&amp;to={today.isoformat()}" in text


def test_profile_all_time_active_by_default(client):
    login(client)
    text = client.get("/profile").get_data(as_text=True)
    assert re.search(r'is-active"[^>]*aria-current="true"\s*>All time<', text)
    assert text.count('aria-current="true"') == 1


def test_profile_this_month_active(client):
    login(client)
    lo, hi = month_bounds()
    text = client.get(f"/profile?from={lo}&to={hi}").get_data(as_text=True)
    assert re.search(r'is-active"[^>]*aria-current="true"\s*>This month<', text)
    assert text.count('aria-current="true"') == 1
