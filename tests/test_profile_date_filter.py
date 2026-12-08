"""Tests for Step 6: the from/to date filter on /profile (spec 06)."""
import calendar
import re
from datetime import date, timedelta

import pytest

import database.db as db
from database.queries import (
    get_category_breakdown,
    get_recent_transactions,
    get_summary_stats,
)

TODAY = date.today()


def day(n):
    return TODAY.replace(day=n)


def iso(n):
    return day(n).isoformat()


def short(d):
    return d.strftime("%d %b %Y")


# ---------------------------------------------------------------- helpers

@pytest.fixture
def client(app):
    return app.test_client()


def login(client, email="demo@spendly.com", password="demo123"):
    return client.post("/login", data={"email": email, "password": password})


@pytest.fixture
def demo_client(client):
    login(client)
    return client


def user_id_for(email):
    conn = db.get_db()
    try:
        return conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()["id"]
    finally:
        conn.close()


def count_expenses():
    conn = db.get_db()
    try:
        return conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
    finally:
        conn.close()


def make_user(client, email="other@example.com", expenses=()):
    """Register a user; expenses is a list of (amount, category, iso_date, description)."""
    client.post(
        "/register",
        data={
            "name": "Other User",
            "email": email,
            "password": "password123",
            "confirm_password": "password123",
        },
    )
    uid = user_id_for(email)
    conn = db.get_db()
    try:
        conn.executemany(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            [(uid, a, c, d, desc) for a, c, d, desc in expenses],
        )
        conn.commit()
    finally:
        conn.close()
    return uid


def get_profile(client, **params):
    return client.get("/profile", query_string=params)


def text(response):
    return response.get_data(as_text=True)


def input_value(html, name):
    """Return the value attribute of the <input name=...> tag, or None."""
    for tag in re.findall(r"<input[^>]*>", html):
        if re.search(r'name="%s"' % name, tag):
            m = re.search(r'value="([^"]*)"', tag)
            return m.group(1) if m else ""
    return None


def preset_anchor(html, label):
    m = re.search(r"<a\b[^>]*>\s*%s\s*</a>" % re.escape(label), html)
    return m.group(0) if m else None


def is_active(html, label):
    anchor = preset_anchor(html, label)
    assert anchor is not None, "Preset link %r not found" % label
    return 'aria-current="true"' in anchor


def href_params(anchor):
    href = re.search(r'href="([^"]*)"', anchor).group(1).replace("&amp;", "&")
    from urllib.parse import parse_qs, urlparse
    q = parse_qs(urlparse(href).query)
    return {k: v[0] for k, v in q.items()}


# ---------------------------------------------------------- query helpers

class TestHelpersWithRange:
    def test_summary_stats_range_day1_to_day10(self, app):
        uid = user_id_for("demo@spendly.com")
        stats = get_summary_stats(uid, start_date=day(1), end_date=day(10))
        assert stats["total_spent"] == 2120.0
        assert stats["transaction_count"] == 4
        assert stats["top_category"] == "Bills"

    def test_recent_transactions_range_newest_first(self, app):
        uid = user_id_for("demo@spendly.com")
        rows = get_recent_transactions(uid, start_date=day(1), end_date=day(10))
        assert [r["date"] for r in rows] == [iso(9), iso(6), iso(4), iso(2)]
        assert len(rows) == 4

    def test_category_breakdown_range_pct_sums_to_100(self, app):
        uid = user_id_for("demo@spendly.com")
        cats = get_category_breakdown(uid, start_date=day(1), end_date=day(10))
        assert {c["name"] for c in cats} == {"Food", "Transport", "Bills", "Health"}
        assert sum(c["pct"] for c in cats) == 100

    def test_bounds_are_inclusive_single_day(self, app):
        uid = user_id_for("demo@spendly.com")
        stats = get_summary_stats(uid, start_date=day(6), end_date=day(6))
        rows = get_recent_transactions(uid, start_date=day(6), end_date=day(6))
        cats = get_category_breakdown(uid, start_date=day(6), end_date=day(6))
        assert stats["total_spent"] == 1200.0
        assert stats["transaction_count"] == 1
        assert len(rows) == 1 and rows[0]["category"] == "Bills" and rows[0]["amount"] == 1200.0
        assert [c["name"] for c in cats] == ["Bills"]
        assert cats[0]["pct"] == 100

    def test_only_start_date(self, app):
        uid = user_id_for("demo@spendly.com")
        stats = get_summary_stats(uid, start_date=day(16))
        assert stats["total_spent"] == 480.0
        assert stats["transaction_count"] == 2

    def test_only_end_date(self, app):
        uid = user_id_for("demo@spendly.com")
        stats = get_summary_stats(uid, end_date=day(5))
        assert stats["total_spent"] == 570.0
        assert stats["transaction_count"] == 2

    def test_no_date_args_equals_all_time(self, app):
        uid = user_id_for("demo@spendly.com")
        stats = get_summary_stats(uid)
        assert stats["total_spent"] == 4999.0
        assert stats["transaction_count"] == 8
        assert stats["top_category"] == "Shopping"
        assert len(get_recent_transactions(uid, limit=100)) == 8
        assert sum(c["pct"] for c in get_category_breakdown(uid)) == 100
        # explicit None must equal omitted
        assert get_summary_stats(uid, start_date=None, end_date=None) == stats

    def test_range_with_no_expenses_returns_empty_values(self, app):
        uid = user_id_for("demo@spendly.com")
        past = date(TODAY.year - 1, 1, 1)
        stats = get_summary_stats(uid, start_date=past, end_date=past + timedelta(days=5))
        assert stats["total_spent"] == 0
        assert stats["transaction_count"] == 0
        assert stats["top_category"] == "—"
        assert get_recent_transactions(uid, start_date=past, end_date=past) == []
        assert get_category_breakdown(uid, start_date=past, end_date=past) == []

    def test_limit_still_applies_with_range(self, app):
        uid = user_id_for("demo@spendly.com")
        rows = get_recent_transactions(uid, limit=2, start_date=day(1), end_date=day(28))
        assert len(rows) == 2

    def test_helpers_isolate_users_within_range(self, app, client):
        other = make_user(client, expenses=[(77.0, "Food", iso(5), "Other lunch")])
        demo = user_id_for("demo@spendly.com")
        assert get_summary_stats(demo, start_date=day(1), end_date=day(10))["total_spent"] == 2120.0
        o = get_summary_stats(other, start_date=day(1), end_date=day(10))
        assert o["total_spent"] == 77.0 and o["transaction_count"] == 1
        assert [r["description"] for r in get_recent_transactions(
            other, start_date=day(1), end_date=day(10))] == ["Other lunch"]

    def test_sql_injection_like_description_is_harmless(self, app, client):
        make_user(client, expenses=[(5.0, "Food", iso(5), "x'; DROP TABLE expenses;--")])
        uid = user_id_for("demo@spendly.com")
        assert get_summary_stats(uid, start_date=day(1), end_date=day(10))["transaction_count"] == 4
        assert count_expenses() == 9


# ------------------------------------------------------------ auth guard

class TestAuthGuard:
    def test_filtered_profile_requires_login(self, client):
        r = get_profile(client, **{"from": iso(1), "to": iso(10)})
        assert r.status_code == 302
        assert "/login" in r.headers["Location"]

    def test_invalid_params_unauthenticated_still_redirects(self, client):
        r = get_profile(client, **{"from": "not-a-date"})
        assert r.status_code == 302
        assert "/login" in r.headers["Location"]


# ---------------------------------------------------------- route: range

class TestRouteFullRange:
    def test_no_params_shows_all_time(self, demo_client):
        r = get_profile(demo_client)
        html = text(r)
        assert r.status_code == 200
        assert "₹4,999.00" in html
        assert "New shoes" in html
        assert "Shopping" in html

    def test_empty_params_show_all_time(self, demo_client):
        r = get_profile(demo_client, **{"from": "", "to": ""})
        assert r.status_code == 200
        assert "₹4,999.00" in text(r)

    def test_full_range_filters_stats_and_rows(self, demo_client):
        r = get_profile(demo_client, **{"from": iso(1), "to": iso(10)})
        html = text(r)
        assert r.status_code == 200
        assert "₹2,120.00" in html
        assert "₹4,999.00" not in html
        for desc in ("Groceries", "Metro card recharge", "Electricity bill", "Pharmacy"):
            assert desc in html, "%s should be in range" % desc
        for desc in ("New shoes", "Movie tickets", "Dinner with friends", "Gift wrapping"):
            assert desc not in html, "%s is outside the range" % desc

    def test_full_range_prefills_inputs(self, demo_client):
        html = text(get_profile(demo_client, **{"from": iso(1), "to": iso(10)}))
        assert input_value(html, "from") == iso(1)
        assert input_value(html, "to") == iso(10)

    def test_form_is_get_to_profile(self, demo_client):
        html = text(get_profile(demo_client))
        forms = [f for f in re.findall(r"<form[^>]*>", html) if "profile" in f]
        assert forms, "Expected a filter form posting to the profile URL"
        assert 'method="get"' in forms[0].lower()
        assert 'type="date"' in html
        assert "Apply" in html

    def test_inclusive_single_day_route(self, demo_client):
        html = text(get_profile(demo_client, **{"from": iso(6), "to": iso(6)}))
        assert "₹1,200.00" in html
        assert "Electricity bill" in html
        assert "Groceries" not in html and "Pharmacy" not in html

    def test_subtitle_shows_range(self, demo_client):
        html = text(get_profile(demo_client, **{"from": iso(1), "to": iso(10)}))
        assert short(day(1)) in html
        assert short(day(10)) in html

    def test_category_breakdown_limited_to_range(self, demo_client):
        html = text(get_profile(demo_client, **{"from": iso(1), "to": iso(10)}))
        assert "Bills" in html
        assert "Entertainment" not in html
        assert "Shopping" not in html

    def test_filter_does_not_change_row_counts(self, app, demo_client):
        before = count_expenses()
        get_profile(demo_client, **{"from": iso(1), "to": iso(10)})
        get_profile(demo_client, **{"from": "bad"})
        assert count_expenses() == before == 8

    def test_isolation_other_users_expenses_hidden(self, client):
        make_user(client, expenses=[(999.0, "Food", iso(5), "Secret other lunch")])
        login(client)
        html = text(get_profile(client, **{"from": iso(1), "to": iso(10)}))
        assert "Secret other lunch" not in html
        assert "₹999.00" not in html
        assert "₹2,120.00" in html

    def test_isolation_other_user_sees_only_own(self, client):
        make_user(client, expenses=[(999.0, "Food", iso(5), "Secret other lunch")])
        login(client, "other@example.com", "password123")
        html = text(get_profile(client, **{"from": iso(1), "to": iso(10)}))
        assert "₹999.00" in html
        assert "Groceries" not in html
        assert "₹2,120.00" not in html

    def test_user_card_unchanged_by_filter(self, demo_client):
        html = text(get_profile(demo_client, **{"from": iso(1), "to": iso(10)}))
        assert "Demo User" in html
        assert "demo@spendly.com" in html

    def test_sql_injection_in_params_is_rejected_safely(self, app, demo_client):
        r = get_profile(demo_client, **{"from": "2026-01-01' OR '1'='1"})
        assert r.status_code == 400
        assert count_expenses() == 8


# ------------------------------------------------------ route: open ended

class TestRouteOpenEnded:
    def test_only_from(self, demo_client):
        r = get_profile(demo_client, **{"from": iso(16)})
        html = text(r)
        assert r.status_code == 200
        assert "₹480.00" in html
        assert "Dinner with friends" in html and "Gift wrapping" in html
        assert "New shoes" not in html
        assert input_value(html, "from") == iso(16)
        assert input_value(html, "to") in ("", None) or input_value(html, "to") == ""

    def test_only_to(self, demo_client):
        r = get_profile(demo_client, **{"to": iso(5)})
        html = text(r)
        assert r.status_code == 200
        assert "₹570.00" in html
        assert "Groceries" in html and "Metro card recharge" in html
        assert "Electricity bill" not in html
        assert input_value(html, "to") == iso(5)

    def test_from_only_subtitle_says_from(self, demo_client):
        html = text(get_profile(demo_client, **{"from": iso(16)}))
        assert "From" in html
        assert short(day(16)) in html

    def test_to_only_subtitle_says_up_to(self, demo_client):
        html = text(get_profile(demo_client, **{"to": iso(5)}))
        assert "Up to" in html
        assert short(day(5)) in html

    def test_from_only_with_empty_to(self, demo_client):
        r = get_profile(demo_client, **{"from": iso(16), "to": ""})
        assert r.status_code == 200
        assert "₹480.00" in text(r)

    def test_inclusive_open_ended_bounds(self, demo_client):
        assert "₹200.00" in text(get_profile(demo_client, **{"from": iso(22)}))
        assert "₹450.00" in text(get_profile(demo_client, **{"to": iso(2)}))


# ------------------------------------------------------- route: validation

class TestRouteValidation:
    @pytest.mark.parametrize("params", [
        {"from": "not-a-date"},
        {"to": "not-a-date"},
        {"from": "2026-13-01"},
        {"from": "2026-02-30"},
        {"from": iso(1), "to": "garbage"},
        {"from": "<script>alert(1)</script>"},
    ])
    def test_invalid_date_returns_400_with_message_and_all_time(self, demo_client, params):
        r = get_profile(demo_client, **params)
        html = text(r)
        assert r.status_code == 400
        assert "Please enter valid dates." in html
        assert "₹4,999.00" in html
        assert "<script>alert(1)</script>" not in html

    def test_reversed_range_returns_400(self, demo_client):
        r = get_profile(demo_client, **{"from": iso(10), "to": iso(1)})
        html = text(r)
        assert r.status_code == 400
        assert "Start date must be on or before end date." in html
        assert "₹4,999.00" in html
        assert "New shoes" in html

    def test_error_has_alert_role(self, demo_client):
        html = text(get_profile(demo_client, **{"from": "nope"}))
        assert 'role="alert"' in html

    def test_valid_request_has_no_alert_error(self, demo_client):
        html = text(get_profile(demo_client, **{"from": iso(1), "to": iso(10)}))
        assert "Please enter valid dates." not in html
        assert "Start date must be on or before end date." not in html

    def test_equal_from_and_to_is_valid(self, demo_client):
        r = get_profile(demo_client, **{"from": iso(6), "to": iso(6)})
        assert r.status_code == 200

    @pytest.mark.parametrize("params", [
        {"from": "garbage"}, {"from": "2026-13-01"},
    ])
    def test_invalid_input_never_500(self, demo_client, params):
        assert get_profile(demo_client, **params).status_code < 500


# ----------------------------------------------------------- empty states

class TestEmptyStates:
    def test_past_range_shows_period_message(self, demo_client):
        past = date(TODAY.year - 1, 1, 1)
        r = get_profile(demo_client, **{"from": past.isoformat(),
                                        "to": (past + timedelta(days=10)).isoformat()})
        html = text(r)
        assert r.status_code == 200
        assert "No expenses in this period." in html
        assert "₹0.00" in html
        assert "No expenses yet." not in html

    def test_new_user_no_range_shows_no_expenses_yet(self, client):
        make_user(client, email="fresh@example.com")
        login(client, "fresh@example.com", "password123")
        html = text(get_profile(client))
        assert "No expenses yet." in html
        assert "No expenses in this period." not in html

    def test_new_user_with_range_shows_period_message(self, client):
        make_user(client, email="fresh@example.com")
        login(client, "fresh@example.com", "password123")
        html = text(get_profile(client, **{"from": iso(1), "to": iso(10)}))
        assert "No expenses in this period." in html
        assert "No expenses yet." not in html

    def test_all_time_with_data_shows_neither_empty_message(self, demo_client):
        html = text(get_profile(demo_client))
        assert "No expenses yet." not in html
        assert "No expenses in this period." not in html


# ---------------------------------------------------------------- presets

class TestPresets:
    def test_all_three_preset_links_present(self, demo_client):
        html = text(get_profile(demo_client))
        for label in ("This month", "Last 30 days", "All time"):
            assert preset_anchor(html, label) is not None, "Missing preset %s" % label

    def test_this_month_link_params(self, demo_client):
        html = text(get_profile(demo_client))
        params = href_params(preset_anchor(html, "This month"))
        last = calendar.monthrange(TODAY.year, TODAY.month)[1]
        assert params["from"] == TODAY.replace(day=1).isoformat()
        assert params["to"] == TODAY.replace(day=last).isoformat()

    def test_last_30_days_link_params(self, demo_client):
        html = text(get_profile(demo_client))
        params = href_params(preset_anchor(html, "Last 30 days"))
        assert params["from"] == (TODAY - timedelta(days=29)).isoformat()
        assert params["to"] == TODAY.isoformat()

    def test_all_time_link_has_no_range_params(self, demo_client):
        html = text(get_profile(demo_client))
        params = href_params(preset_anchor(html, "All time"))
        assert "from" not in params and "to" not in params

    def test_no_params_marks_all_time_active_only(self, demo_client):
        html = text(get_profile(demo_client))
        assert is_active(html, "All time")
        assert not is_active(html, "This month")
        assert not is_active(html, "Last 30 days")

    def test_this_month_url_marks_this_month_active_only(self, demo_client):
        last = calendar.monthrange(TODAY.year, TODAY.month)[1]
        html = text(get_profile(demo_client, **{
            "from": TODAY.replace(day=1).isoformat(),
            "to": TODAY.replace(day=last).isoformat()}))
        assert is_active(html, "This month")
        assert not is_active(html, "All time")
        assert "₹4,999.00" in html

    def test_last_30_days_url_marks_it_active(self, demo_client):
        html = text(get_profile(demo_client, **{
            "from": (TODAY - timedelta(days=29)).isoformat(),
            "to": TODAY.isoformat()}))
        assert is_active(html, "Last 30 days")
        assert not is_active(html, "All time")

    def test_custom_range_marks_no_preset_active(self, demo_client):
        html = text(get_profile(demo_client, **{"from": iso(1), "to": iso(10)}))
        for label in ("This month", "Last 30 days", "All time"):
            assert not is_active(html, label), "%s should not be active" % label

    def test_following_this_month_link_works(self, demo_client):
        html = text(get_profile(demo_client))
        href = re.search(r'href="([^"]*)"', preset_anchor(html, "This month")).group(1)
        r = demo_client.get(href.replace("&amp;", "&"))
        assert r.status_code == 200
        assert "₹4,999.00" in text(r)

    def test_error_view_shows_all_time_active(self, demo_client):
        html = text(get_profile(demo_client, **{"from": "bad"}))
        assert is_active(html, "All time")
