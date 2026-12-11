"""Tests for Step 7: Add Expense from Profile (spec 07-add-expense-from-profile.md)."""
import re
from datetime import date
from pathlib import Path

import pytest

import database.db as db
from database.queries import create_expense

DEMO_EMAIL = "demo@spendly.com"
DEMO_PASSWORD = "demo123"
ADD_URL = "/expenses/add"

MSG_REQUIRED = "Amount, category and date are required."
MSG_AMOUNT = "Please enter an amount between ₹0.01 and ₹1,00,00,000."
MSG_CATEGORY = "Please choose a valid category."
MSG_DATE = "Please enter a valid date."
MSG_DESC = "Description must be 200 characters or fewer."

TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "templates" / "expense_form.html"


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def login(client, email=DEMO_EMAIL, password=DEMO_PASSWORD):
    return client.post("/login", data={"email": email, "password": password})


def today():
    return date.today().isoformat()


def valid_form(**overrides):
    form = {
        "amount": "250",
        "category": "Food",
        "date": today(),
        "description": "Lunch",
    }
    form.update(overrides)
    return {k: v for k, v in form.items() if v is not None}


def count_expenses(user_id=None):
    conn = db.get_db()
    try:
        if user_id is None:
            return conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
        return conn.execute(
            "SELECT COUNT(*) FROM expenses WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
    finally:
        conn.close()


def user_id_for(email):
    conn = db.get_db()
    try:
        return conn.execute(
            "SELECT id FROM users WHERE email = ?", (email,)
        ).fetchone()[0]
    finally:
        conn.close()


def fetch_expense(expense_id):
    conn = db.get_db()
    try:
        return conn.execute(
            "SELECT * FROM expenses WHERE id = ?", (expense_id,)
        ).fetchone()
    finally:
        conn.close()


def latest_expense():
    conn = db.get_db()
    try:
        return conn.execute(
            "SELECT * FROM expenses ORDER BY id DESC LIMIT 1"
        ).fetchone()
    finally:
        conn.close()


@pytest.fixture
def demo_id(app):
    return user_id_for(DEMO_EMAIL)


@pytest.fixture
def auth_client(client):
    login(client)
    return client


@pytest.fixture
def second_client(app):
    """A separate client logged in as a freshly registered second user."""
    c = app.test_client()
    c.post(
        "/register",
        data={
            "name": "Second User",
            "email": "second@example.com",
            "password": "secret123",
            "confirm_password": "secret123",
        },
    )
    login(c, "second@example.com", "secret123")
    return c


# --------------------------------------------------------------------------
# Slice 1: show the form
# --------------------------------------------------------------------------
class TestAuthGuard:
    def test_get_add_expense_logged_out_redirects_to_login(self, client):
        response = client.get(ADD_URL)
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]

    def test_post_add_expense_logged_out_redirects_to_login_and_saves_nothing(
        self, client, app
    ):
        before = count_expenses()
        response = client.post(ADD_URL, data=valid_form())
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]
        assert count_expenses() == before, "Logged-out POST must not save anything"


class TestAddExpenseForm:
    def test_get_logged_in_returns_200(self, auth_client):
        response = auth_client.get(ADD_URL)
        assert response.status_code == 200

    def test_form_lists_every_category_as_option(self, auth_client):
        response = auth_client.get(ADD_URL)
        for category in db.CATEGORIES:
            assert re.search(
                r'<option[^>]*>\s*' + re.escape(category) + r"\s*</option>",
                response.get_data(as_text=True),
            ), f"Expected option for category {category}"

    def test_form_has_seven_categories(self):
        assert len(db.CATEGORIES) == 7

    def test_form_date_defaults_to_today(self, auth_client):
        html = auth_client.get(ADD_URL).get_data(as_text=True)
        assert f'value="{today()}"' in html, "Date should be pre-filled with today"

    def test_form_posts_to_add_expense(self, auth_client):
        html = auth_client.get(ADD_URL).get_data(as_text=True)
        assert re.search(r'<form[^>]*method="post"', html, re.I)
        assert re.search(r'<form[^>]*action="/expenses/add"', html)

    @pytest.mark.parametrize("field", ["amount", "category", "date", "description"])
    def test_form_has_field_with_label(self, auth_client, field):
        html = auth_client.get(ADD_URL).get_data(as_text=True)
        assert re.search(rf'name="{field}"', html), f"Missing field {field}"
        # every input has a <label for=...> matching an element id
        ids = re.findall(r'<(?:input|select)[^>]*name="%s"[^>]*>' % field, html)
        assert ids, f"No element for {field}"
        id_match = re.search(r'id="([^"]+)"', ids[0])
        assert id_match, f"Field {field} needs an id for its label"
        assert re.search(rf'<label[^>]*for="{re.escape(id_match.group(1))}"', html)

    def test_form_has_save_button_and_cancel_link(self, auth_client):
        html = auth_client.get(ADD_URL).get_data(as_text=True)
        assert "Save expense" in html
        assert "Cancel" in html
        assert re.search(r'<a[^>]*href="/profile"[^>]*>\s*Cancel', html)

    def test_form_amount_label(self, auth_client):
        assert "Amount (₹)" in auth_client.get(ADD_URL).get_data(as_text=True)

    def test_form_description_has_maxlength_200(self, auth_client):
        html = auth_client.get(ADD_URL).get_data(as_text=True)
        assert 'maxlength="200"' in html

    def test_profile_links_to_add_expense(self, auth_client):
        html = auth_client.get("/profile").get_data(as_text=True)
        assert 'href="/expenses/add"' in html
        assert "Add expense" in html

    def test_template_has_no_inline_styles_or_hex_colours(self):
        source = TEMPLATE_PATH.read_text(encoding="utf-8")
        assert "style=" not in source, "No inline styles allowed"
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b", source), "No hex colours allowed"


# --------------------------------------------------------------------------
# create_expense helper
# --------------------------------------------------------------------------
class TestCreateExpenseHelper:
    def test_create_expense_inserts_row_and_returns_id(self, app, demo_id):
        new_id = create_expense(demo_id, 123.45, "Bills", "2026-05-06", "Power")
        assert isinstance(new_id, int)
        row = fetch_expense(new_id)
        assert row is not None
        assert row["user_id"] == demo_id
        assert row["amount"] == pytest.approx(123.45)
        assert row["category"] == "Bills"
        assert row["date"] == "2026-05-06"
        assert row["description"] == "Power"

    def test_create_expense_none_description_stored_as_null(self, app, demo_id):
        new_id = create_expense(demo_id, 10.0, "Food", "2026-05-06", None)
        assert fetch_expense(new_id)["description"] is None

    def test_create_expense_sql_injection_stored_literally(self, app, demo_id):
        payload = "x'); DROP TABLE expenses; --"
        new_id = create_expense(demo_id, 10.0, "Food", "2026-05-06", payload)
        assert fetch_expense(new_id)["description"] == payload
        assert count_expenses() >= 9, "expenses table must still exist"


# --------------------------------------------------------------------------
# Slice 2: happy path
# --------------------------------------------------------------------------
class TestSaveValidExpense:
    def test_valid_post_redirects_to_profile(self, auth_client):
        response = auth_client.post(ADD_URL, data=valid_form())
        assert response.status_code == 302
        assert response.headers["Location"].endswith("/profile")

    def test_valid_post_inserts_exactly_one_row_for_logged_in_user(
        self, auth_client, demo_id
    ):
        before = count_expenses(demo_id)
        auth_client.post(ADD_URL, data=valid_form())
        assert count_expenses(demo_id) == before + 1
        assert before == 8

    def test_valid_post_stores_given_values(self, auth_client, demo_id):
        auth_client.post(ADD_URL, data=valid_form())
        row = latest_expense()
        assert row["user_id"] == demo_id
        assert row["amount"] == pytest.approx(250.0)
        assert row["category"] == "Food"
        assert row["date"] == today()
        assert row["description"] == "Lunch"

    def test_profile_shows_new_expense_total_after_redirect(self, auth_client):
        response = auth_client.post(ADD_URL, data=valid_form(), follow_redirects=True)
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert "Lunch" in html
        assert "₹5,249.00" in html

    def test_profile_shows_nine_transactions_after_save(self, auth_client, demo_id):
        auth_client.post(ADD_URL, data=valid_form())
        assert count_expenses(demo_id) == 9
        html = auth_client.get("/profile").get_data(as_text=True)
        assert "Lunch" in html

    def test_refreshing_profile_does_not_duplicate_expense(self, auth_client, demo_id):
        auth_client.post(ADD_URL, data=valid_form())
        auth_client.get("/profile")
        auth_client.get("/profile")
        assert count_expenses(demo_id) == 9

    def test_empty_description_stored_as_null(self, auth_client):
        auth_client.post(ADD_URL, data=valid_form(description=""))
        assert latest_expense()["description"] is None

    def test_missing_description_field_is_allowed(self, auth_client, demo_id):
        response = auth_client.post(ADD_URL, data=valid_form(description=None))
        assert response.status_code == 302
        assert count_expenses(demo_id) == 9

    def test_whitespace_only_description_stored_as_null(self, auth_client):
        auth_client.post(ADD_URL, data=valid_form(description="    "))
        assert latest_expense()["description"] is None

    def test_description_whitespace_is_collapsed(self, auth_client):
        auth_client.post(ADD_URL, data=valid_form(description="  big    lunch   out "))
        assert latest_expense()["description"] == "big lunch out"

    def test_amount_is_rounded_to_two_places(self, auth_client):
        auth_client.post(ADD_URL, data=valid_form(amount="12.345678"))
        assert latest_expense()["amount"] == pytest.approx(round(12.345678, 2))

    @pytest.mark.parametrize("amount", ["0.01", "10000000"])
    def test_boundary_amounts_accepted(self, auth_client, amount):
        response = auth_client.post(ADD_URL, data=valid_form(amount=amount))
        assert response.status_code == 302, f"Amount {amount} should be accepted"
        assert latest_expense()["amount"] == pytest.approx(float(amount))

    def test_every_category_can_be_saved(self, auth_client, demo_id):
        for category in db.CATEGORIES:
            response = auth_client.post(ADD_URL, data=valid_form(category=category))
            assert response.status_code == 302, f"{category} should be accepted"
        assert count_expenses(demo_id) == 8 + len(db.CATEGORIES)

    def test_future_date_is_allowed(self, auth_client):
        response = auth_client.post(ADD_URL, data=valid_form(date="2099-01-31"))
        assert response.status_code == 302
        assert latest_expense()["date"] == "2099-01-31"

    def test_form_user_id_is_ignored(self, auth_client, demo_id):
        other_id = demo_id + 999
        auth_client.post(ADD_URL, data=valid_form(user_id=str(other_id)))
        row = latest_expense()
        assert row["user_id"] == demo_id, "user_id must come from the session"

    def test_form_user_id_of_other_real_user_is_ignored(
        self, auth_client, second_client, demo_id
    ):
        second_id = user_id_for("second@example.com")
        auth_client.post(ADD_URL, data=valid_form(user_id=str(second_id)))
        assert count_expenses(second_id) == 0
        assert latest_expense()["user_id"] == demo_id

    def test_sql_injection_in_description_is_stored_safely(self, auth_client):
        payload = "'); DROP TABLE expenses; --"
        response = auth_client.post(ADD_URL, data=valid_form(description=payload))
        assert response.status_code == 302
        assert latest_expense()["description"] == payload
        assert count_expenses() >= 9

    def test_html_in_description_is_escaped_on_profile(self, auth_client):
        auth_client.post(
            ADD_URL, data=valid_form(description="<script>alert(1)</script>")
        )
        html = auth_client.get("/profile").get_data(as_text=True)
        assert "<script>alert(1)</script>" not in html


class TestIsolationBetweenUsers:
    def test_new_expense_not_visible_to_other_user(self, auth_client, second_client):
        auth_client.post(ADD_URL, data=valid_form(description="DemoOnlyLunch"))
        html = second_client.get("/profile").get_data(as_text=True)
        assert "DemoOnlyLunch" not in html

    def test_second_user_expense_saved_for_second_user_only(
        self, auth_client, second_client, demo_id
    ):
        second_id = user_id_for("second@example.com")
        response = second_client.post(
            ADD_URL, data=valid_form(description="SecondUserLunch")
        )
        assert response.status_code == 302
        assert count_expenses(second_id) == 1
        assert count_expenses(demo_id) == 8
        html = auth_client.get("/profile").get_data(as_text=True)
        assert "SecondUserLunch" not in html

    def test_second_user_sees_own_expense_on_profile(self, second_client):
        second_client.post(ADD_URL, data=valid_form(description="MineAlone"))
        html = second_client.get("/profile").get_data(as_text=True)
        assert "MineAlone" in html
        assert "₹250.00" in html


# --------------------------------------------------------------------------
# Slice 3: validation errors
# --------------------------------------------------------------------------
class TestValidationErrors:
    @pytest.mark.parametrize(
        "overrides",
        [
            {"amount": None},
            {"category": None},
            {"date": None},
            {"amount": ""},
            {"category": ""},
            {"date": ""},
        ],
        ids=[
            "no-amount",
            "no-category",
            "no-date",
            "empty-amount",
            "empty-category",
            "empty-date",
        ],
    )
    def test_missing_required_field_returns_400(self, auth_client, overrides):
        before = count_expenses()
        response = auth_client.post(ADD_URL, data=valid_form(**overrides))
        assert response.status_code == 400
        assert MSG_REQUIRED in response.get_data(as_text=True)
        assert count_expenses() == before

    @pytest.mark.parametrize(
        "amount",
        ["abc", "0", "-5", "nan", "inf", "-inf", "10000001", "0.001", "1e999"],
    )
    def test_invalid_amount_returns_400(self, auth_client, amount):
        before = count_expenses()
        response = auth_client.post(ADD_URL, data=valid_form(amount=amount))
        assert response.status_code == 400, f"Amount {amount!r} should be rejected"
        assert MSG_AMOUNT in response.get_data(as_text=True)
        assert count_expenses() == before

    @pytest.mark.parametrize("amount", ["NaN", "Infinity"])
    def test_nan_and_infinity_variants_rejected_not_500(self, auth_client, amount):
        before = count_expenses()
        response = auth_client.post(ADD_URL, data=valid_form(amount=amount))
        assert response.status_code == 400
        assert count_expenses() == before

    @pytest.mark.parametrize("category", ["Groceries", "food", "'; DROP TABLE x; --"])
    def test_unknown_category_returns_400(self, auth_client, category):
        before = count_expenses()
        response = auth_client.post(ADD_URL, data=valid_form(category=category))
        assert response.status_code == 400
        assert MSG_CATEGORY in response.get_data(as_text=True)
        assert count_expenses() == before

    @pytest.mark.parametrize(
        "bad_date", ["2026-13-01", "not-a-date", "2026-02-30", "01/02/2026"]
    )
    def test_invalid_date_returns_400(self, auth_client, bad_date):
        before = count_expenses()
        response = auth_client.post(ADD_URL, data=valid_form(date=bad_date))
        assert response.status_code == 400
        assert MSG_DATE in response.get_data(as_text=True)
        assert count_expenses() == before

    def test_description_of_201_chars_returns_400(self, auth_client):
        before = count_expenses()
        response = auth_client.post(ADD_URL, data=valid_form(description="a" * 201))
        assert response.status_code == 400
        assert MSG_DESC in response.get_data(as_text=True)
        assert count_expenses() == before

    def test_description_of_200_chars_is_accepted(self, auth_client):
        response = auth_client.post(ADD_URL, data=valid_form(description="a" * 200))
        assert response.status_code == 302
        assert latest_expense()["description"] == "a" * 200

    def test_first_error_follows_spec_order(self, auth_client):
        """Missing fields are reported before amount/category/date/description errors."""
        response = auth_client.post(
            ADD_URL,
            data={"amount": "abc", "category": "Groceries", "date": "", "description": ""},
        )
        assert response.status_code == 400
        assert MSG_REQUIRED in response.get_data(as_text=True)

    def test_amount_error_reported_before_category_error(self, auth_client):
        response = auth_client.post(
            ADD_URL, data=valid_form(amount="-1", category="Groceries")
        )
        assert response.status_code == 400
        html = response.get_data(as_text=True)
        assert MSG_AMOUNT in html
        assert MSG_CATEGORY not in html

    def test_error_message_is_in_alert_element(self, auth_client):
        response = auth_client.post(ADD_URL, data=valid_form(amount="abc"))
        html = response.get_data(as_text=True)
        assert re.search(r'role="alert"', html), "Error should use role=alert"

    def test_no_error_message_on_fresh_form(self, auth_client):
        html = auth_client.get(ADD_URL).get_data(as_text=True)
        assert 'role="alert"' not in html

    def test_error_keeps_description_and_category(self, auth_client):
        response = auth_client.post(
            ADD_URL,
            data=valid_form(amount="abc", category="Transport", description="Taxi home"),
        )
        html = response.get_data(as_text=True)
        assert response.status_code == 400
        assert "Taxi home" in html, "Description should be kept"
        assert re.search(
            r'<option[^>]*value="Transport"[^>]*selected', html
        ) or re.search(
            r'<option[^>]*selected[^>]*value="Transport"', html
        ), "Submitted category should be selected"

    def test_error_keeps_amount_and_date(self, auth_client):
        response = auth_client.post(
            ADD_URL, data=valid_form(category="Groceries", amount="77.5", date="2026-03-04")
        )
        html = response.get_data(as_text=True)
        assert response.status_code == 400
        assert "77.5" in html, "Amount should be kept"
        assert "2026-03-04" in html, "Date should be kept"

    def test_user_id_ignored_even_on_error(self, auth_client):
        before = count_expenses()
        response = auth_client.post(
            ADD_URL, data=valid_form(amount="abc", user_id="1")
        )
        assert response.status_code == 400
        assert count_expenses() == before


# --------------------------------------------------------------------------
# Slice 4: date filter integration
# --------------------------------------------------------------------------
class TestDateFilterIntegration:
    def test_past_year_expense_found_with_exact_day_filter(self, auth_client):
        auth_client.post(
            ADD_URL, data=valid_form(date="2025-03-15", description="LastYearItem")
        )
        html = auth_client.get("/profile?from=2025-03-15&to=2025-03-15").get_data(
            as_text=True
        )
        assert "LastYearItem" in html

    def test_past_year_expense_not_in_current_month_range(self, auth_client):
        auth_client.post(
            ADD_URL, data=valid_form(date="2025-03-15", description="LastYearItem")
        )
        first = date.today().replace(day=1).isoformat()
        html = auth_client.get(f"/profile?from={first}&to={today()}").get_data(
            as_text=True
        )
        assert "LastYearItem" not in html

    def test_past_year_day_filter_shows_only_that_expense(self, auth_client):
        auth_client.post(
            ADD_URL,
            data=valid_form(date="2025-03-15", description="LastYearItem", amount="40"),
        )
        html = auth_client.get("/profile?from=2025-03-15&to=2025-03-15").get_data(
            as_text=True
        )
        assert "₹40.00" in html
        # Seeded descriptions/amounts are all in the current month, so the
        # all-time seeded total must not appear in this one-day view.
        assert "₹4,999.00" not in html
        assert "₹5,039.00" not in html

    def test_date_stored_as_canonical_iso_text(self, auth_client):
        auth_client.post(ADD_URL, data=valid_form(date="2026-12-01"))
        assert latest_expense()["date"] == "2026-12-01"


# --------------------------------------------------------------------------
# Slice 6: session cookie config
# --------------------------------------------------------------------------
class TestSessionCookieConfig:
    def test_session_cookie_samesite_is_lax(self, app):
        assert app.config.get("SESSION_COOKIE_SAMESITE") == "Lax"

    def test_login_cookie_carries_samesite_lax(self, client):
        response = login(client)
        cookies = response.headers.getlist("Set-Cookie")
        assert any("samesite=lax" in c.lower() for c in cookies), (
            f"Expected SameSite=Lax in session cookie, got {cookies}"
        )


# --------------------------------------------------------------------------
# Out of scope: other placeholders stay untouched
# --------------------------------------------------------------------------
class TestRoutingNames:
    def test_add_expense_endpoint_name_resolves_to_expected_path(self, app):
        from flask import url_for

        with app.test_request_context():
            assert url_for("add_expense") == ADD_URL
