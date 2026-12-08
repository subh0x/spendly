import calendar
import os
import re
import sqlite3
from datetime import date, timedelta
from functools import wraps

from dotenv import load_dotenv
from flask import Flask, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import get_db, init_db, seed_db
from database.queries import (
    get_category_breakdown,
    get_recent_transactions,
    get_summary_stats,
    get_user_by_id,
)

load_dotenv()  # read .env into os.environ; real environment variables take precedence

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY")
if not app.secret_key:
    raise RuntimeError("SECRET_KEY is not set. Copy .env.example to .env and set it.")

with app.app_context():
    init_db()
    seed_db()


EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def validate_registration(name, email, password, confirm_password):
    """Return the first validation error message, or None if the input is valid."""
    if not (name and email and password and confirm_password):
        return "All fields are required."
    if not 2 <= len(name) <= 100:
        return "Name must be between 2 and 100 characters."
    if len(email) > 254 or not EMAIL_RE.fullmatch(email):
        return "Please enter a valid email address."
    if not 8 <= len(password) <= 128:
        return "Password must be between 8 and 128 characters."
    if not (any(c.isalpha() for c in password) and any(c.isdigit() for c in password)):
        return "Password must contain at least one letter and one number."
    if password != confirm_password:
        return "Passwords do not match."
    return None


def login_required(view):
    """Redirect to /login when nobody is signed in."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def parse_date_range(args):
    """Read ?from=&to= into (start, end, error); start/end are date or None.

    On an error both bounds are None, so the page falls back to all time.
    """
    raw_from = args.get("from", "").strip()
    raw_to = args.get("to", "").strip()
    try:
        start = date.fromisoformat(raw_from) if raw_from else None
        end = date.fromisoformat(raw_to) if raw_to else None
    except ValueError:
        return None, None, "Please enter valid dates."
    if start and end and start > end:
        return None, None, "Start date must be on or before end date."
    return start, end, None


def date_presets(today, start, end):
    """Quick-range links for the profile filter, marking the one matching (start, end)."""
    first = today.replace(day=1)
    last = today.replace(day=calendar.monthrange(today.year, today.month)[1])
    options = [
        ("This month", first, last),
        ("Last 30 days", today - timedelta(days=29), today),
        ("All time", None, None),
    ]
    return [
        {
            "label": label,
            # url_for drops None values, so "All time" is plain /profile.
            "url": url_for("profile", **{
                "from": lo.isoformat() if lo else None,
                "to": hi.isoformat() if hi else None,
            }),
            "active": (lo, hi) == (start, end),
        }
        for label, lo, hi in options
    ]



@app.template_filter("inr")
def inr(amount):
    """1899 -> '₹1,899.00'."""
    return f"₹{amount:,.2f}"


@app.template_filter("date_short")
def date_short(iso):
    """'2026-12-22' -> '22 Dec 2026'."""
    return date.fromisoformat(iso).strftime("%d %b %Y")


@app.context_processor
def inject_current_user():
    """Make the logged-in user's name available to every template (navbar)."""
    user_id = session.get("user_id")
    if not user_id:
        return {"current_user": None}
    conn = get_db()
    try:
        user = conn.execute("SELECT name FROM users WHERE id = ?", (user_id,)).fetchone()
    finally:
        conn.close()
    return {"current_user": user}

# ------------------------------------------------------------------ #
# Routes                                                           #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("profile"))
    if request.method == "GET":
        return render_template("register.html")

    name = " ".join(request.form.get("name", "").split())
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")

    error = validate_registration(name, email, password, confirm_password)
    if not error:
        conn = get_db()
        try:
            conn.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                (name, email, generate_password_hash(password)),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            # UNIQUE(email) is the single source of truth for duplicates.
            error = "An account with that email already exists."
        finally:
            conn.close()

    if error:
        return render_template("register.html", error=error, name=name, email=email), 400
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("profile"))
    if request.method == "GET":
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    user = None
    if email and password:
        conn = get_db()
        try:
            user = conn.execute(
                "SELECT id, password_hash FROM users WHERE email = ?", (email,)
            ).fetchone()
        finally:
            conn.close()

    if user and check_password_hash(user["password_hash"], password):
        session.clear()  # drop anything left from before login
        session["user_id"] = user["id"]
        return redirect(url_for("profile"))

    # One generic message, so the form never reveals which emails have accounts.
    return render_template(
        "login.html", error="Invalid email or password.", email=email
    ), 401


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("landing"))


@app.route("/profile")
@login_required
def profile():
    user_id = session["user_id"]
    user = get_user_by_id(user_id)
    if user is None:  # account no longer exists; drop the stale session
        session.clear()
        return redirect(url_for("login"))
    start, end, error = parse_date_range(request.args)
    span = {"start_date": start, "end_date": end}
    return render_template(
        "profile.html",
        user=user,
        stats=get_summary_stats(user_id, **span),
        transactions=get_recent_transactions(user_id, **span),
        categories=get_category_breakdown(user_id, **span),
        range_from=start.isoformat() if start else "",
        range_to=end.isoformat() if end else "",
        filtered=bool(start or end),
        error=error,
        presets=date_presets(date.today(), start, end),
    ), (400 if error else 200)


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/expenses/add")
def add_expense():
    return "Add expense — coming in Step 7"


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
