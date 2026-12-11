"""Step 5: profile page backed by real queries (database/queries.py)."""
from datetime import date

import pytest

from database.db import get_db
from database.queries import (
    get_category_breakdown,
    get_recent_transactions,
    get_summary_stats,
    get_user_by_id,
)

DEMO = {"email": "demo@spendly.com", "password": "demo123"}


@pytest.fixture
def demo_id(app):
    conn = get_db()
    try:
        return conn.execute("SELECT id FROM users WHERE email = ?", (DEMO["email"],)).fetchone()["id"]
    finally:
        conn.close()


@pytest.fixture
def empty_user_id(client):
    """A freshly registered user with no expenses."""
    client.post("/register", data={
        "name": "Asha Rao",
        "email": "asha@example.com",
        "password": "secret123",
        "confirm_password": "secret123",
    })
    conn = get_db()
    try:
        return conn.execute("SELECT id FROM users WHERE email = 'asha@example.com'").fetchone()["id"]
    finally:
        conn.close()


def add_expense(user_id, amount, category, date, description="Test"):
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO expenses (user_id, amount, category, date, description) VALUES (?, ?, ?, ?, ?)",
            (user_id, amount, category, date, description),
        )
        conn.commit()
    finally:
        conn.close()


def profile_html(client, **creds):
    client.post("/login", data=creds or DEMO)
    return client.get("/profile").get_data(as_text=True)


# ---- user info (shared) -------------------------------------------------- #

def test_get_user_by_id(demo_id):
    user = get_user_by_id(demo_id)
    assert user["name"] == "Demo User"
    assert user["email"] == "demo@spendly.com"
    assert user["initials"] == "DU"
    assert len(user["member_since"].split()) == 2  # "Month YYYY"


def test_get_user_by_id_missing(app):
    assert get_user_by_id(99999) is None


def test_profile_requires_login(client):
    r = client.get("/profile")
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/login")


def test_profile_shows_real_user(client, empty_user_id):
    text = profile_html(client, email="asha@example.com", password="secret123")
    assert "Asha Rao" in text and "asha@example.com" in text and "AR" in text
    assert "demo@spendly.com" not in text


def test_profile_stale_session_redirects(client):
    with client.session_transaction() as s:
        s["user_id"] = 99999
    r = client.get("/profile")
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/login")


# ---- summary stats ------------------------------------------ #

def test_summary_stats_demo(demo_id):
    stats = get_summary_stats(demo_id)
    assert stats == {"total_spent": 4999.0, "transaction_count": 8, "top_category": "Shopping"}


def test_summary_stats_empty_user(empty_user_id):
    assert get_summary_stats(empty_user_id) == {
        "total_spent": 0, "transaction_count": 0, "top_category": "—",
    }


def test_summary_stats_isolation(demo_id, empty_user_id):
    before = get_summary_stats(demo_id)
    add_expense(empty_user_id, 100.0, "Food", "2026-12-01")
    add_expense(empty_user_id, 250.5, "Bills", "2026-12-02")
    assert get_summary_stats(demo_id) == before
    assert get_summary_stats(empty_user_id) == {
        "total_spent": 350.5, "transaction_count": 2, "top_category": "Bills",
    }


def test_summary_stats_tie_break_by_name(empty_user_id):
    add_expense(empty_user_id, 200.0, "Transport", "2026-12-01")
    add_expense(empty_user_id, 200.0, "Health", "2026-12-02")
    assert get_summary_stats(empty_user_id)["top_category"] == "Health"


def test_profile_route_stats_demo(client):
    text = profile_html(client)
    assert "₹4,999.00" in text
    assert "Shopping" in text


def test_profile_route_stats_empty_user(client, empty_user_id):
    text = profile_html(client, email="asha@example.com", password="secret123")
    assert "₹0.00" in text
    assert "—" in text


# ---- transaction history ------------------------------------ #

def test_recent_transactions_newest_first(demo_id):
    txns = get_recent_transactions(demo_id)
    assert len(txns) == 8
    assert set(txns[0]) == {"id", "date", "description", "category", "amount"}
    dates = [t["date"] for t in txns]
    assert dates == sorted(dates, reverse=True)
    assert txns[0]["description"] == "Gift wrapping"
    assert txns[-1]["description"] == "Groceries"


def test_recent_transactions_limit(empty_user_id):
    for d in range(1, 13):
        add_expense(empty_user_id, 10.0 * d, "Food", f"2026-01-{d:02d}")
    txns = get_recent_transactions(empty_user_id)
    assert len(txns) == 10
    assert txns[0]["date"] == "2026-01-12"
    assert len(get_recent_transactions(empty_user_id, limit=3)) == 3


def test_recent_transactions_empty_user(empty_user_id):
    assert get_recent_transactions(empty_user_id) == []


def test_recent_transactions_isolated(demo_id, empty_user_id):
    add_expense(empty_user_id, 999.0, "Bills", "2099-01-01", "Not demo's")
    descriptions = [t["description"] for t in get_recent_transactions(demo_id)]
    assert "Not demo's" not in descriptions
    assert len(descriptions) == 8


def test_profile_transaction_badges(client):
    text = profile_html(client)
    assert text.count('<span class="profile-badge') == 8
    assert text.index("Gift wrapping") < text.index("Groceries")


def test_profile_transactions_empty_state(client, empty_user_id):
    text = profile_html(client, email="asha@example.com", password="secret123")
    assert "No expenses yet." in text
    assert "profile-badge" not in text


# ---- category breakdown ------------------------------------- #

def test_category_breakdown_demo(demo_id):
    cats = get_category_breakdown(demo_id)
    assert len(cats) == 7
    amounts = [c["amount"] for c in cats]
    assert amounts == sorted(amounts, reverse=True)
    assert cats[0]["name"] == "Shopping"
    assert cats[0]["amount"] == 1899.0
    assert cats[0]["pct"] == 38
    assert all(isinstance(c["pct"], int) for c in cats)
    assert all(isinstance(c["amount"], float) for c in cats)
    assert sum(c["pct"] for c in cats) == 100


def test_category_breakdown_rounding_sums_to_100(empty_user_id):
    # Three equal shares round to 33/33/33 = 99; the first absorbs the remainder.
    for cat in ("Food", "Bills", "Health"):
        add_expense(empty_user_id, 100, cat, "2026-12-01")
    cats = get_category_breakdown(empty_user_id)
    assert [c["pct"] for c in cats] == [34, 33, 33]
    assert [c["name"] for c in cats] == ["Bills", "Food", "Health"]  # ties: name asc


def test_category_breakdown_single_category(empty_user_id):
    add_expense(empty_user_id, 50, "Food", "2026-12-01")
    add_expense(empty_user_id, 25.5, "Food", "2026-12-02")
    assert get_category_breakdown(empty_user_id) == [
        {"name": "Food", "amount": 75.5, "pct": 100}
    ]


def test_category_breakdown_empty(empty_user_id):
    assert get_category_breakdown(empty_user_id) == []


def test_category_breakdown_isolation(demo_id, empty_user_id):
    add_expense(empty_user_id, 10, "Other", "2026-12-01")
    assert get_category_breakdown(empty_user_id) == [
        {"name": "Other", "amount": 10.0, "pct": 100}
    ]
    demo_cats = get_category_breakdown(demo_id)
    assert len(demo_cats) == 7
    assert sum(c["amount"] for c in demo_cats) == 4999.0


def test_profile_category_breakdown_route(client):
    text = profile_html(client)
    assert text.count('<progress class="profile-bar"') == 7
    assert 'value="38"' in text
    assert "No spending to break down yet." not in text


def test_profile_category_breakdown_empty_route(client, empty_user_id):
    text = profile_html(client, email="asha@example.com", password="secret123")
    assert "profile-bar" not in text
    assert '<p class="profile-empty">No spending to break down yet.</p>' in text


# ---- date filter (Step 6) ------------------------------------------------ #

def d(n):
    return date.today().replace(day=n)


def test_summary_stats_in_range(demo_id):
    s = get_summary_stats(demo_id, start_date=d(1), end_date=d(10))
    assert s == {"total_spent": 2120.0, "transaction_count": 4, "top_category": "Bills"}


def test_recent_transactions_in_range(demo_id):
    rows = get_recent_transactions(demo_id, start_date=d(1), end_date=d(10))
    assert [r["date"] for r in rows] == [d(n).isoformat() for n in (9, 6, 4, 2)]


def test_category_breakdown_in_range(demo_id):
    cats = get_category_breakdown(demo_id, start_date=d(1), end_date=d(10))
    assert {c["name"] for c in cats} == {"Bills", "Food", "Health", "Transport"}
    assert sum(c["pct"] for c in cats) == 100


def test_range_bounds_inclusive(demo_id):
    rows = get_recent_transactions(demo_id, start_date=d(6), end_date=d(6))
    assert [(r["category"], r["amount"]) for r in rows] == [("Bills", 1200.0)]


def test_no_range_unchanged(demo_id):
    assert get_summary_stats(demo_id)["total_spent"] == 4999.0
    assert len(get_category_breakdown(demo_id)) == 7


def test_range_isolation(demo_id, empty_user_id):
    add_expense(empty_user_id, 999, "Food", d(5).isoformat())
    assert get_summary_stats(demo_id, start_date=d(1), end_date=d(10))["total_spent"] == 2120.0
