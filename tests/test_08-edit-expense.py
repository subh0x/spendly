"""Tests for Step 8: Edit Expense (written from .claude/specs/08-edit-expense.md)."""
import calendar
import re
from datetime import date
from pathlib import Path

import pytest

import database.db as db

DEMO = {"email": "demo@spendly.com", "password": "demo123"}
ROOT = Path(__file__).resolve().parent.parent

MSG_REQUIRED = "Amount, category and date are required."
MSG_AMOUNT = "Please enter an amount between ₹0.01 and ₹1,00,00,000."
MSG_CATEGORY = "Please choose a valid category."
MSG_DATE = "Please enter a valid date."
MSG_DESC = "Description must be 200 characters or fewer."


# ---- helpers ------------------------------------------------------------- #

def login(client, **overrides):
    return client.post("/login", data={**DEMO, **overrides})


def register_and_login(client, email="second@example.com", name="Second User",
                       password="secret123"):
    client.post("/register", data={
        "name": name, "email": email,
        "password": password, "confirm_password": password,
    })
    client.post("/login", data={"email": email, "password": password})


def fetch_expense(expense_id):
    conn = db.get_db()
    try:
        row = conn.execute(
            "SELECT id, user_id, amount, category, date, description "
            "FROM expenses WHERE id = ?", (expense_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def count_expenses():
    conn = db.get_db()
    try:
        return conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
    finally:
        conn.close()


def groceries_id():
    conn = db.get_db()
    try:
        return conn.execute(
            "SELECT id FROM expenses WHERE description = ?", ("Groceries",)
        ).fetchone()[0]
    finally:
        conn.close()


def demo_user_id():
    conn = db.get_db()
    try:
        return conn.execute(
            "SELECT id FROM users WHERE email = ?", (DEMO["email"],)
        ).fetchone()[0]
    finally:
        conn.close()


def edit_url(expense_id):
    return f"/expenses/{expense_id}/edit"


def valid_form(**overrides):
    data = {
        "amount": "500",
        "category": "Shopping",
        "date": date.today().replace(day=2).isoformat(),
        "description": "Weekly groceries",
    }
    data.update(overrides)
    return data


@pytest.fixture
def gid(app):
    return groceries_id()


@pytest.fixture
def demo(client):
    login(client)
    return client


@pytest.fixture
def original(gid):
    return fetch_expense(gid)


# ---- Auth guard ---------------------------------------------------------- #

def test_get_edit_logged_out_redirects_to_login(client, gid):
    r = client.get(edit_url(gid))
    assert r.status_code == 302
    assert "/login" in r.headers["Location"]


def test_post_edit_logged_out_redirects_and_changes_nothing(client, gid, original):
    r = client.post(edit_url(gid), data=valid_form())
    assert r.status_code == 302
    assert "/login" in r.headers["Location"]
    assert fetch_expense(gid) == original


# ---- GET: pre-filled form ------------------------------------------------ #

class TestEditForm:
    def test_owner_gets_200_with_headings(self, demo, gid):
        r = demo.get(edit_url(gid))
        assert r.status_code == 200
        assert b"Edit expense" in r.data
        assert b"Save changes" in r.data
        assert b"Save expense" not in r.data

    def test_form_posts_to_edit_url(self, demo, gid):
        text = demo.get(edit_url(gid)).get_data(as_text=True)
        assert f'action="{edit_url(gid)}"' in text

    def test_form_prefilled_with_stored_values(self, demo, gid, original):
        text = demo.get(edit_url(gid)).get_data(as_text=True)
        assert re.search(r'name="amount"[^>]*value="450(\.0+)?"', text, re.S), \
            "amount should be prefilled with 450"
        assert re.search(r'<option value="Food"\s+selected', text), \
            "stored category should be selected"
        assert f'value="{original["date"]}"' in text
        assert 'value="Groceries"' in text

    def test_null_description_renders_empty_not_none(self, demo, gid):
        conn = db.get_db()
        conn.execute("UPDATE expenses SET description = NULL WHERE id = ?", (gid,))
        conn.commit()
        conn.close()
        text = demo.get(edit_url(gid)).get_data(as_text=True)
        assert 'name="description"' in text
        assert "None" not in text
        assert re.search(r'name="description"[^>]*value=""', text, re.S)

    def test_cancel_links_to_profile(self, demo, gid):
        text = demo.get(edit_url(gid)).get_data(as_text=True)
        assert 'href="/profile"' in text


# ---- Ownership / 404 ----------------------------------------------------- #

class TestOwnership:
    def test_missing_id_get_404(self, demo):
        assert demo.get(edit_url(999999)).status_code == 404

    def test_missing_id_post_404(self, demo):
        before = count_expenses()
        assert demo.post(edit_url(999999), data=valid_form()).status_code == 404
        assert count_expenses() == before

    def test_other_users_expense_get_404_same_body_as_missing(self, client, gid):
        register_and_login(client)
        other = client.get(edit_url(gid))
        missing = client.get(edit_url(999999))
        assert other.status_code == 404
        assert missing.status_code == 404
        assert other.data == missing.data, "404 bodies must not reveal ownership"

    def test_other_users_expense_post_404_and_unchanged(self, client, gid, original):
        register_and_login(client)
        other = client.post(edit_url(gid), data=valid_form())
        missing = client.post(edit_url(999999), data=valid_form())
        assert other.status_code == 404
        assert missing.status_code == 404
        assert other.data == missing.data
        assert fetch_expense(gid) == original

    def test_other_user_invalid_post_still_404_not_400(self, client, gid, original):
        register_and_login(client)
        r = client.post(edit_url(gid), data=valid_form(amount=""))
        assert r.status_code == 404
        assert fetch_expense(gid) == original


# ---- POST: valid edits --------------------------------------------------- #

class TestValidEdit:
    def test_valid_post_redirects_to_profile(self, demo, gid):
        r = demo.post(edit_url(gid), data=valid_form())
        assert r.status_code == 302
        assert r.headers["Location"].endswith("/profile")

    def test_row_updated_in_place(self, demo, gid, original):
        demo.post(edit_url(gid), data=valid_form(date="2026-12-03"))
        row = fetch_expense(gid)
        assert row["id"] == gid
        assert row["user_id"] == original["user_id"]
        assert float(row["amount"]) == 500.0
        assert row["category"] == "Shopping"
        assert row["date"] == "2026-12-03"
        assert row["description"] == "Weekly groceries"

    def test_expense_count_unchanged(self, demo, gid):
        before = count_expenses()
        demo.post(edit_url(gid), data=valid_form())
        assert count_expenses() == before

    def test_other_rows_untouched(self, demo, gid):
        conn = db.get_db()
        others = [dict(r) for r in conn.execute(
            "SELECT * FROM expenses WHERE id != ? ORDER BY id", (gid,))]
        conn.close()
        demo.post(edit_url(gid), data=valid_form())
        conn = db.get_db()
        after = [dict(r) for r in conn.execute(
            "SELECT * FROM expenses WHERE id != ? ORDER BY id", (gid,))]
        conn.close()
        assert others == after

    def test_profile_shows_new_values_and_total(self, demo, gid):
        r = demo.post(edit_url(gid), data=valid_form(), follow_redirects=True)
        assert r.status_code == 200
        text = r.get_data(as_text=True)
        assert "Weekly groceries" in text
        assert "₹5,049.00" in text
        assert "Groceries" not in text
        links = set(re.findall(r'/expenses/(\d+)/edit', text))
        assert len(links) == 8, "still 8 transactions"

    def test_refreshing_profile_changes_nothing(self, demo, gid):
        demo.post(edit_url(gid), data=valid_form())
        first = demo.get("/profile").data
        second = demo.get("/profile").data
        assert first == second
        assert count_expenses() == 8

    def test_blank_description_stored_as_null(self, demo, gid):
        r = demo.post(edit_url(gid), data=valid_form(description=""))
        assert r.status_code == 302
        assert fetch_expense(gid)["description"] is None

    def test_whitespace_description_stored_as_null(self, demo, gid):
        demo.post(edit_url(gid), data=valid_form(description="   "))
        assert fetch_expense(gid)["description"] is None

    def test_form_user_id_and_id_fields_ignored(self, client, gid, original):
        register_and_login(client)  # second user logged in
        # second user owns an expense of their own
        conn = db.get_db()
        uid = conn.execute("SELECT id FROM users WHERE email = ?",
                           ("second@example.com",)).fetchone()[0]
        cur = conn.execute(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)", (uid, 10, "Food", "2026-12-01", "Mine"))
        conn.commit()
        mine = cur.lastrowid
        conn.close()
        demo_id = original["user_id"]

        r = client.post(edit_url(mine), data=valid_form(
            user_id=str(demo_id), id=str(gid)))
        assert r.status_code == 302
        assert fetch_expense(gid) == original, "form id must not redirect the edit"
        row = fetch_expense(mine)
        assert row["user_id"] == uid, "form user_id must be ignored"
        assert row["description"] == "Weekly groceries"

    def test_form_user_id_cannot_reassign_owner(self, demo, gid, original):
        demo.post(edit_url(gid), data=valid_form(user_id="9999", id="9999"))
        row = fetch_expense(gid)
        assert row["user_id"] == original["user_id"]
        assert row["description"] == "Weekly groceries"
        assert fetch_expense(9999) is None

    def test_amount_rounded_to_two_places(self, demo, gid):
        demo.post(edit_url(gid), data=valid_form(amount="12.345"))
        assert round(float(fetch_expense(gid)["amount"]), 2) == float(
            fetch_expense(gid)["amount"])

    def test_description_200_chars_accepted(self, demo, gid):
        r = demo.post(edit_url(gid), data=valid_form(description="x" * 200))
        assert r.status_code == 302
        assert fetch_expense(gid)["description"] == "x" * 200

    def test_sql_injection_in_description_stored_literally(self, demo, gid):
        payload = "'); DROP TABLE expenses;--"
        r = demo.post(edit_url(gid), data=valid_form(description=payload))
        assert r.status_code == 302
        assert fetch_expense(gid)["description"] == payload
        assert count_expenses() == 8


# ---- POST: validation errors --------------------------------------------- #

class TestValidationErrors:
    @pytest.mark.parametrize("override,message", [
        ({"amount": ""}, MSG_REQUIRED),
        ({"category": ""}, MSG_REQUIRED),
        ({"date": ""}, MSG_REQUIRED),
        ({"amount": "nan"}, MSG_AMOUNT),
        ({"amount": "inf"}, MSG_AMOUNT),
        ({"amount": "abc"}, MSG_AMOUNT),
        ({"amount": "0"}, MSG_AMOUNT),
        ({"amount": "-5"}, MSG_AMOUNT),
        ({"amount": "0.001"}, MSG_AMOUNT),
        ({"amount": "10000001"}, MSG_AMOUNT),
        ({"category": "Groceries"}, MSG_CATEGORY),
        ({"date": "2026-13-01"}, MSG_DATE),
        ({"date": "not-a-date"}, MSG_DATE),
        ({"description": "x" * 201}, MSG_DESC),
    ])
    def test_invalid_input_returns_400_with_message_and_row_unchanged(
            self, demo, gid, original, override, message):
        r = demo.post(edit_url(gid), data=valid_form(**override))
        assert r.status_code == 400
        assert message in r.get_data(as_text=True)
        assert fetch_expense(gid) == original

    def test_missing_fields_entirely_returns_400(self, demo, gid, original):
        r = demo.post(edit_url(gid), data={})
        assert r.status_code == 400
        assert MSG_REQUIRED in r.get_data(as_text=True)
        assert fetch_expense(gid) == original

    def test_first_error_wins_required_before_amount_range(self, demo, gid):
        r = demo.post(edit_url(gid), data=valid_form(amount="0", date=""))
        assert r.status_code == 400
        text = r.get_data(as_text=True)
        assert MSG_REQUIRED in text
        assert MSG_AMOUNT not in text

    def test_form_keeps_typed_values_not_stored_ones(self, demo, gid):
        r = demo.post(edit_url(gid), data=valid_form(
            category="Bills", description="Typed text", amount="abc"))
        text = r.get_data(as_text=True)
        assert r.status_code == 400
        assert "Typed text" in text
        assert re.search(r'<option value="Bills"\s+selected', text)
        assert 'value="Groceries"' not in text

    def test_form_action_still_points_at_edit_url_after_error(self, demo, gid):
        text = demo.post(edit_url(gid), data=valid_form(amount="")).get_data(as_text=True)
        assert f'action="{edit_url(gid)}"' in text
        assert "Edit expense" in text
        assert "Save changes" in text

    def test_error_alert_is_rendered(self, demo, gid):
        text = demo.post(edit_url(gid), data=valid_form(amount="")).get_data(as_text=True)
        assert 'role="alert"' in text


# ---- Step 6 date filter -------------------------------------------------- #

class TestDateFilter:
    def test_edited_date_leaves_month_view_and_appears_on_day_filter(self, demo, gid):
        today = date.today()
        first = today.replace(day=1).isoformat()
        last = today.replace(
            day=calendar.monthrange(today.year, today.month)[1]).isoformat()
        past = "2025-03-15"
        demo.post(edit_url(gid), data=valid_form(
            date=past, description="Old groceries"))

        month_view = demo.get(f"/profile?from={first}&to={last}").get_data(as_text=True)
        assert "Old groceries" not in month_view

        day_view = demo.get(f"/profile?from={past}&to={past}").get_data(as_text=True)
        assert "Old groceries" in day_view
        assert len(set(re.findall(r'/expenses/(\d+)/edit', day_view))) == 1

    def test_date_stored_in_canonical_form(self, demo, gid):
        demo.post(edit_url(gid), data=valid_form(date="2025-03-05"))
        assert fetch_expense(gid)["date"] == "2025-03-05"


# ---- Profile Edit links -------------------------------------------------- #

class TestProfileEditLinks:
    def test_every_transaction_has_edit_link_with_aria_label(self, demo):
        text = demo.get("/profile").get_data(as_text=True)
        conn = db.get_db()
        ids = [r[0] for r in conn.execute(
            "SELECT id FROM expenses WHERE user_id = ?", (demo_user_id(),))]
        conn.close()
        assert len(ids) == 8
        for i in ids:
            m = re.search(
                r'<a\b[^>]*href="' + re.escape(edit_url(i)) + r'"[^>]*>', text)
            assert m, f"missing Edit link for expense {i}"
            assert "aria-label=" in m.group(0), "Edit link needs an aria-label"

    def test_groceries_link_label_names_the_expense(self, demo, gid):
        text = demo.get("/profile").get_data(as_text=True)
        m = re.search(r'<a\b[^>]*href="' + re.escape(edit_url(gid)) + r'"[^>]*>', text)
        assert m
        label = re.search(r'aria-label="([^"]*)"', m.group(0)).group(1)
        assert label.startswith("Edit")
        assert "Groceries" in label

    def test_aria_labels_are_distinct(self, demo):
        text = demo.get("/profile").get_data(as_text=True)
        labels = re.findall(r'<a\b[^>]*href="/expenses/\d+/edit"[^>]*aria-label="([^"]*)"', text)
        assert len(labels) == 8
        assert len(set(labels)) == len(labels), "labels should tell the links apart"

    def test_actions_column_header_is_accessible(self, demo):
        text = demo.get("/profile").get_data(as_text=True)
        assert "Actions" in text

    def test_edit_link_navigates_to_form(self, demo, gid):
        assert demo.get(edit_url(gid)).status_code == 200

    def test_other_user_profile_has_no_links_to_demo_expenses(self, client, gid):
        register_and_login(client)
        text = client.get("/profile").get_data(as_text=True)
        assert edit_url(gid) not in text


# ---- Shared template and add flow ---------------------------------------- #

class TestSharedTemplate:
    def test_expense_form_template_exists_and_old_one_gone(self):
        assert (ROOT / "templates" / "expense_form.html").is_file()
        assert not (ROOT / "templates" / "add_expense.html").exists()

    @pytest.mark.parametrize("name", ["expense_form.html", "profile.html"])
    def test_no_inline_styles_or_hex_colours(self, name):
        text = (ROOT / "templates" / name).read_text(encoding="utf-8")
        assert 'style="' not in text, f"inline style in {name}"
        assert re.search(r"#[0-9a-fA-F]{3,8}\b", text) is None, f"hex colour in {name}"

    def test_add_form_still_renders_add_mode(self, demo):
        r = demo.get("/expenses/add")
        text = r.get_data(as_text=True)
        assert r.status_code == 200
        assert "Add an expense" in text
        assert "Save expense" in text
        assert 'action="/expenses/add"' in text
        assert "Save changes" not in text

    def test_add_expense_still_creates_row_and_redirects(self, demo):
        before = count_expenses()
        r = demo.post("/expenses/add", data=valid_form(description="Brand new"))
        assert r.status_code == 302
        assert r.headers["Location"].endswith("/profile")
        assert count_expenses() == before + 1

    def test_add_invalid_still_returns_400(self, demo):
        r = demo.post("/expenses/add", data=valid_form(amount=""))
        assert r.status_code == 400
        assert MSG_REQUIRED in r.get_data(as_text=True)

    def test_add_logged_out_redirects_to_login(self, client):
        r = client.get("/expenses/add")
        assert r.status_code == 302
        assert "/login" in r.headers["Location"]


# ---- Query helpers (database/queries.py) --------------------------------- #

def second_user_id(client):
    register_and_login(client)
    conn = db.get_db()
    try:
        return conn.execute(
            "SELECT id FROM users WHERE email = ?", ("second@example.com",)
        ).fetchone()[0]
    finally:
        conn.close()


class TestQueryHelpers:
    def test_get_expense_is_scoped_to_owner(self, client, gid):
        from database.queries import get_expense
        second = second_user_id(client)
        row = get_expense(demo_user_id(), gid)
        assert set(row) == {"id", "amount", "category", "date", "description"}
        assert (row["amount"], row["category"], row["description"]) == (
            450.0, "Food", "Groceries")
        assert get_expense(second, gid) is None
        assert get_expense(demo_user_id(), 999999) is None

    def test_update_expense_changes_only_owned_row(self, client, gid):
        from database.queries import update_expense
        second = second_user_id(client)
        before = count_expenses()
        assert update_expense(demo_user_id(), gid, 12.5, "Bills", "2026-02-03", "Changed")
        row = fetch_expense(gid)
        assert (row["amount"], row["category"], row["date"], row["description"]) == (
            12.5, "Bills", "2026-02-03", "Changed")
        assert row["user_id"] == demo_user_id()
        assert update_expense(second, gid, 1.0, "Food", "2026-01-01", "Hijack") is False
        assert fetch_expense(gid)["description"] == "Changed"
        assert count_expenses() == before

    def test_update_that_matches_no_row_gives_404(self, demo, gid, monkeypatch):
        # Simulates the expense being deleted between the ownership check and the update.
        import app as app_module
        monkeypatch.setattr(app_module, "update_expense", lambda *a, **k: False)
        assert demo.post(edit_url(gid), data=valid_form()).status_code == 404
