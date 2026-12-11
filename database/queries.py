"""Query helpers for expenses and the profile page.

Pure functions: no Flask imports. Each opens its own connection via get_db()
and closes it before returning. Every expense query is scoped to one user_id.
Callers pass already-validated values; validation of request input lives in app.py.
"""
from datetime import datetime

from database.db import get_db


def _date_clause(start_date, end_date):
    """Return (' AND date >= ? AND date <= ?', [iso, iso]) for the bounds given.

    Bounds are datetime.date or None; isoformat() gives the canonical
    YYYY-MM-DD form that the text comparison on expenses.date needs.
    """
    sql, params = "", []
    if start_date:
        sql += " AND date >= ?"
        params.append(start_date.isoformat())
    if end_date:
        sql += " AND date <= ?"
        params.append(end_date.isoformat())
    return sql, params


def get_user_by_id(user_id):
    """Return {name, email, initials, member_since} or None if no such user."""
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT name, email, created_at FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    return {
        "name": row["name"],
        "email": row["email"],
        "initials": "".join(word[0] for word in row["name"].split()[:2]).upper(),
        # created_at is SQLite datetime('now'): 'YYYY-MM-DD HH:MM:SS'
        "member_since": datetime.strptime(row["created_at"][:10], "%Y-%m-%d").strftime("%B %Y"),
    }


def get_expense(user_id, expense_id):
    """Return {id, amount, category, date, description} for one of user_id's
    expenses, or None if it doesn't exist or belongs to someone else."""
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT id, amount, category, date, description FROM expenses "
            "WHERE id = ? AND user_id = ?",
            (expense_id, user_id),
        ).fetchone()
    finally:
        conn.close()
    return dict(row) if row else None


# ---- writes ------------------------------------------------- #

def create_expense(user_id, amount, category, expense_date, description):
    """Insert one expense for user_id and return its new id.

    expense_date is an ISO 'YYYY-MM-DD' string; description may be None.
    """
    conn = get_db()
    try:
        cursor = conn.execute(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, amount, category, expense_date, description),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def update_expense(user_id, expense_id, amount, category, expense_date, description):
    """Overwrite one of user_id's expenses; return True if a row was updated.

    The user_id filter makes it a no-op (False) for someone else's expense.
    """
    conn = get_db()
    try:
        cursor = conn.execute(
            "UPDATE expenses SET amount = ?, category = ?, date = ?, description = ? "
            "WHERE id = ? AND user_id = ?",
            (amount, category, expense_date, description, expense_id, user_id),
        )
        conn.commit()
        return cursor.rowcount == 1
    finally:
        conn.close()


def remove_expense(user_id, expense_id):
    """Delete one of user_id's expenses; return True if a row was deleted.

    The user_id filter makes it a no-op (False) for someone else's expense.
    """
    conn = get_db()
    try:
        cursor = conn.execute(
            "DELETE FROM expenses WHERE id = ? AND user_id = ?",
            (expense_id, user_id),
        )
        conn.commit()
        return cursor.rowcount == 1
    finally:
        conn.close()


# ---- summary stats ------------------------------------------ #

def get_summary_stats(user_id, start_date=None, end_date=None):
    """Return {total_spent, transaction_count, top_category} for one user,
    optionally within [start_date, end_date]."""
    where, params = _date_clause(start_date, end_date)
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total, COUNT(*) AS n "
            "FROM expenses WHERE user_id = ?" + where,
            (user_id, *params),
        ).fetchone()
        top = conn.execute(
            "SELECT category FROM expenses WHERE user_id = ?" + where +
            " GROUP BY category ORDER BY SUM(amount) DESC, category ASC LIMIT 1",
            (user_id, *params),
        ).fetchone()
    finally:
        conn.close()
    return {
        "total_spent": float(row["total"]),
        "transaction_count": row["n"],
        "top_category": top["category"] if top else "—",
    }


# ---- transaction history ------------------------------------ #

def get_recent_transactions(user_id, limit=10, start_date=None, end_date=None):
    """Return up to `limit` expenses, newest first, as dicts,
    optionally within [start_date, end_date]."""
    where, params = _date_clause(start_date, end_date)
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT id, date, description, category, amount FROM expenses "
            "WHERE user_id = ?" + where + " ORDER BY date DESC, id DESC LIMIT ?",
            (user_id, *params, limit),
        ).fetchall()
    finally:
        conn.close()
    return [
        {
            "id": row["id"],
            "date": row["date"],
            "description": row["description"],
            "category": row["category"],
            "amount": row["amount"],
        }
        for row in rows
    ]


# ---- category breakdown ------------------------------------- #

def get_category_breakdown(user_id, start_date=None, end_date=None):
    """Return [{name, amount, pct}] ordered by amount desc; pct sums to 100.
    Optionally within [start_date, end_date]."""
    where, params = _date_clause(start_date, end_date)
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT category, SUM(amount) AS amount FROM expenses "
            "WHERE user_id = ?" + where + " GROUP BY category "
            "ORDER BY amount DESC, category ASC",
            (user_id, *params),
        ).fetchall()
    finally:
        conn.close()
    grand_total = sum(row["amount"] for row in rows)
    if not rows or grand_total <= 0:
        return []
    breakdown = [
        {
            "name": row["category"],
            "amount": float(row["amount"]),
            "pct": int(round(row["amount"] / grand_total * 100)),
        }
        for row in rows
    ]
    # Integer rounding can drift off 100; the largest category absorbs it.
    breakdown[0]["pct"] += 100 - sum(c["pct"] for c in breakdown)
    return breakdown
