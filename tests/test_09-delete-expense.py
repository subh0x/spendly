"""Tests for Step 9: Delete Expense (written from .claude/specs/09-delete-expense.md)."""
import re
from datetime import date
from pathlib import Path

import pytest

import database.db as db
from database.queries import remove_expense

DEMO = {"email": "demo@spendly.com", "password": "demo123"}
SECOND = {"email": "second@example.com", "password": "secret123"}
ROOT = Path(__file__).resolve().parent.parent
MISSING_ID = 999999


# ---- helpers ------------------------------------------------------------- #

def login(client, **overrides):
    return client.post("/login", data={**DEMO, **overrides})


def register_and_login(client, name="Second User", **creds):
    creds = {**SECOND, **creds}
    client.post("/register", data={
        "name": name, "email": creds["email"],
        "password": creds["password"], "confirm_password": creds["password"],
    })
    r = client.post("/login", data=creds)
    # Fail here, not later as a confusing 404/302 mismatch.
    assert r.status_code == 302 and r.headers["Location"].endswith("/profile")


def query(sql, params=()):
    conn = db.get_db()
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def fetch_expense(expense_id):
    rows = query(
        "SELECT id, user_id, amount, category, date, description "
        "FROM expenses WHERE id = ?", (expense_id,)
    )
    return dict(rows[0]) if rows else None


def all_expense_ids():
    return {row["id"] for row in query("SELECT id FROM expenses")}


def expense_id_by_description(description):
    return query("SELECT id FROM expenses WHERE description = ?", (description,))[0]["id"]


def user_id_by_email(email):
    return query("SELECT id FROM users WHERE email = ?", (email,))[0]["id"]


def make_other_user():
    """A user created directly in the DB (never logs in)."""
    conn = db.get_db()
    try:
        cursor = conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            ("Other", "other@example.com", "x"),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def insert_expense(user_id, amount=99.0, category="Other", expense_date=None,
                   description=None):
    conn = db.get_db()
    try:
        cursor = conn.execute(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, amount, category,
             expense_date or date.today().isoformat(), description),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def delete_url(expense_id):
    return f"/expenses/{expense_id}/delete"


def date_short(iso):
    return date.fromisoformat(iso).strftime("%d %b %Y")


@pytest.fixture
def gid(app):
    return expense_id_by_description("Groceries")


@pytest.fixture
def demo(client):
    login(client)
    return client


# ---- Slice 1: confirmation page ------------------------------------------ #

def test_get_logged_out_redirects_to_login(client, gid):
    r = client.get(delete_url(gid))
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/login")


def test_get_owner_shows_confirmation(demo, gid):
    r = demo.get(delete_url(gid))
    text = r.get_data(as_text=True)
    assert r.status_code == 200
    assert "Delete expense" in text
    # Static template text: Jinja doesn't escape it, so the apostrophe stays literal.
    assert "This can't be undone." in text
    assert "Groceries" in text
    assert "₹450.00" in text
    assert "profile-badge cat-food" in text
    assert date_short(fetch_expense(gid)["date"]) in text
    assert f'<form method="POST" action="{delete_url(gid)}">' in text
    assert re.search(r"<button[^>]*>\s*Delete expense\s*</button>", text)
    assert re.search(r'<a [^>]*href="/profile"[^>]*>\s*Cancel\s*</a>', text)


def test_get_null_description_shows_category(demo):
    eid = insert_expense(user_id_by_email(DEMO["email"]), category="Health")
    text = demo.get(delete_url(eid)).get_data(as_text=True)
    assert "None" not in text
    assert "<dd>Health</dd>" in text  # description falls back to the category
    assert "profile-badge cat-health" in text  # badge class is lowercased


def test_get_never_deletes(demo, gid):
    before = all_expense_ids()
    for _ in range(3):
        assert demo.get(delete_url(gid)).status_code == 200
    assert all_expense_ids() == before
    # Cancel just goes back to the profile, where the expense is still listed.
    assert "Groceries" in demo.get("/profile").get_data(as_text=True)


def test_profile_has_labelled_delete_link_after_edit_per_row(demo):
    text = demo.get("/profile").get_data(as_text=True)
    ids = all_expense_ids()
    for eid in ids:
        assert text.index(f'href="/expenses/{eid}/edit"') < text.index(f'href="{delete_url(eid)}"')
    assert len(re.findall(r'aria-label="Delete ', text)) == len(ids)


def test_profile_delete_link_aria_label_names_expense(demo, gid):
    eid = insert_expense(user_id_by_email(DEMO["email"]), category="Health")
    text = demo.get("/profile").get_data(as_text=True)
    assert f'aria-label="Delete Groceries, {date_short(fetch_expense(gid)["date"])}"' in text
    assert f'aria-label="Delete Health, {date_short(fetch_expense(eid)["date"])}"' in text


# ---- Slice 2: delete (happy path) ---------------------------------------- #

def test_remove_expense_deletes_only_owned_target(client, gid):
    register_and_login(client)
    second = user_id_by_email(SECOND["email"])
    demo_id = user_id_by_email(DEMO["email"])
    pharmacy = expense_id_by_description("Pharmacy")
    snapshot = fetch_expense(pharmacy)
    before = all_expense_ids()

    assert remove_expense(second, gid) is False
    assert remove_expense(demo_id, MISSING_ID) is False
    assert all_expense_ids() == before

    assert remove_expense(demo_id, gid) is True
    assert all_expense_ids() == before - {gid}
    assert fetch_expense(pharmacy) == snapshot


def test_post_deletes_and_redirects_to_profile(demo, gid):
    # The confirmation form sends no fields, so this POST sends none either.
    r = demo.post(delete_url(gid))
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/profile")
    assert fetch_expense(gid) is None

    # Seed-coupled on purpose: demo has 8 expenses totalling ₹4,999.00, Groceries is ₹450.
    # The all-time view doesn't depend on today's date.
    text = demo.get("/profile").get_data(as_text=True)
    assert "₹4,549.00" in text
    assert re.search(r'class="profile-stat-value">\s*7\s*<', text)
    assert "Groceries" not in text
    assert "Dinner with friends" in text  # Food stays in the breakdown


def test_post_ignores_id_and_user_id_fields(demo, gid):
    pharmacy = expense_id_by_description("Pharmacy")
    before = all_expense_ids()
    r = demo.post(delete_url(gid), data={"id": pharmacy, "user_id": 999})
    assert r.status_code == 302
    assert all_expense_ids() == before - {gid}


def test_after_delete_get_and_post_give_404(demo, gid):
    assert demo.post(delete_url(gid)).status_code == 302
    before = all_expense_ids()
    assert demo.get(delete_url(gid)).status_code == 404
    assert demo.post(delete_url(gid)).status_code == 404
    assert all_expense_ids() == before


def test_delete_that_matches_no_row_gives_404(demo, gid, monkeypatch):
    # Simulates the expense being deleted between the ownership check and the delete.
    import app as app_module
    monkeypatch.setattr(app_module, "remove_expense", lambda *a, **k: False)
    assert demo.post(delete_url(gid)).status_code == 404


# ---- Slice 3: ownership and access --------------------------------------- #

def test_post_logged_out_redirects_and_deletes_nothing(client, gid):
    before = all_expense_ids()
    r = client.post(delete_url(gid))
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/login")
    assert all_expense_ids() == before


def test_other_users_and_missing_ids_give_identical_404s(client, gid):
    register_and_login(client)
    before = all_expense_ids()
    responses = [
        client.get(delete_url(gid)), client.get(delete_url(MISSING_ID)),
        client.post(delete_url(gid)), client.post(delete_url(MISSING_ID)),
    ]
    assert {r.status_code for r in responses} == {404}
    assert len({r.get_data() for r in responses}) == 1, "404s must be indistinguishable"
    assert all_expense_ids() == before


def test_demo_cannot_delete_other_users_expense(demo, gid):
    theirs = insert_expense(make_other_user(), description="Theirs")
    assert demo.get(delete_url(theirs)).status_code == 404
    assert demo.post(delete_url(theirs)).status_code == 404
    assert fetch_expense(theirs) is not None
    # The demo deleting their own expense leaves the other user's alone.
    demo.post(delete_url(gid))
    assert fetch_expense(theirs) is not None


def test_second_user_can_delete_own_expense_only(client, gid):
    register_and_login(client)
    mine = insert_expense(user_id_by_email(SECOND["email"]), description="Mine")
    assert client.post(delete_url(mine)).status_code == 302
    assert fetch_expense(mine) is None
    assert fetch_expense(gid) is not None


# ---- Slice 4: date filter ------------------------------------------------ #

def test_delete_updates_filtered_view(demo, gid):
    # Single-day ranges keep this independent of today's date.
    day = fetch_expense(gid)["date"]
    last_year = date.today().year - 1
    inside = f"/profile?from={day}&to={day}"
    outside = f"/profile?from={last_year}-01-01&to={last_year}-12-31"

    outside_before = demo.get(outside).get_data(as_text=True)
    assert "₹450.00" in demo.get(inside).get_data(as_text=True)

    demo.post(delete_url(gid))

    inside_after = demo.get(inside).get_data(as_text=True)
    assert "Groceries" not in inside_after
    assert re.search(r'class="profile-stat-value">\s*₹0\.00\s*<', inside_after)
    assert re.search(r'class="profile-stat-value">\s*0\s*<', inside_after)
    assert demo.get(outside).get_data(as_text=True) == outside_before


# ---- Slice 5: templates -------------------------------------------------- #

@pytest.mark.parametrize("name", ["delete_expense.html", "profile.html"])
def test_no_inline_styles_or_hex_colours(name):
    text = (ROOT / "templates" / name).read_text(encoding="utf-8")
    assert 'style="' not in text, f"inline style in {name}"
    assert re.search(r"#[0-9a-fA-F]{3,8}\b", text) is None, f"hex colour in {name}"


def test_delete_template_extends_base_and_has_no_script():
    text = (ROOT / "templates" / "delete_expense.html").read_text(encoding="utf-8")
    assert text.lstrip().startswith('{% extends "base.html" %}')
    assert "<script" not in text.lower()


# ---- Regression: add and edit still work --------------------------------- #

def test_add_expense_still_works(demo):
    before = len(all_expense_ids())
    r = demo.post("/expenses/add", data={
        "amount": "12.50", "category": "Food",
        "date": date.today().isoformat(), "description": "Smoke add",
    })
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/profile")
    assert len(all_expense_ids()) == before + 1
    assert demo.get("/expenses/add").status_code == 200


def test_edit_expense_still_works(demo, gid):
    r = demo.post(f"/expenses/{gid}/edit", data={
        "amount": "500.00", "category": "Food",
        "date": fetch_expense(gid)["date"], "description": "Groceries edited",
    })
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/profile")
    row = fetch_expense(gid)
    assert (row["amount"], row["description"]) == (500.0, "Groceries edited")
    assert demo.get(f"/expenses/{gid}/edit").status_code == 200
