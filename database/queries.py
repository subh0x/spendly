"""Read-only query helpers for the profile page.

Pure functions: no Flask imports. Each opens its own connection via get_db()
and closes it before returning. Every expense query is scoped to one user_id.
"""
from datetime import datetime

from database.db import get_db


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


# ---- summary stats ------------------------------------------ #

def get_summary_stats(user_id):
    """Return {total_spent, transaction_count, top_category} for one user."""
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total, COUNT(*) AS n "
            "FROM expenses WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        top = conn.execute(
            "SELECT category FROM expenses WHERE user_id = ? "
            "GROUP BY category ORDER BY SUM(amount) DESC, category ASC LIMIT 1",
            (user_id,),
        ).fetchone()
    finally:
        conn.close()
    return {
        "total_spent": float(row["total"]),
        "transaction_count": row["n"],
        "top_category": top["category"] if top else "—",
    }


# ---- transaction history ------------------------------------ #

def get_recent_transactions(user_id, limit=10):
    """Return up to `limit` expenses, newest first, as dicts."""
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT date, description, category, amount FROM expenses "
            "WHERE user_id = ? ORDER BY date DESC, id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    finally:
        conn.close()
    return [
        {
            "date": row["date"],
            "description": row["description"],
            "category": row["category"],
            "amount": row["amount"],
        }
        for row in rows
    ]


# ---- category breakdown ------------------------------------- #

def get_category_breakdown(user_id):
    """Return [{name, amount, pct}] ordered by amount desc; pct sums to 100."""
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT category, SUM(amount) AS amount FROM expenses "
            "WHERE user_id = ? GROUP BY category "
            "ORDER BY amount DESC, category ASC",
            (user_id,),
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
