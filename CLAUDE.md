# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

**Spendly** — a Flask + SQLite expense tracker (currency: rupees), built as a step-by-step learning project. Much of the app is intentionally scaffolded: placeholder routes and stub files are labelled with the "Step N" in which they get implemented. When implementing a step, replace the placeholder in place rather than adding parallel code.

## Commands

```bash
source venv/bin/activate          # venv/ is local and gitignored
pip install -r requirements.txt   # flask, werkzeug, python-dotenv, pytest, pytest-flask
cp .env.example .env              # then set SECRET_KEY (see below)
python app.py                     # dev server with debug on, at http://localhost:5001 (not 5000)
pytest                            # run tests (tests/ uses a temp DB via conftest.py; never touches expense_tracker.db)
pytest tests/test_x.py::test_name # run a single test
```

`SECRET_KEY` signs the Flask session cookie. `app.py` loads it from `.env` (gitignored) with `python-dotenv`, and a real environment variable takes precedence. The app refuses to start without it. Generate one with `python -c "import secrets; print(secrets.token_hex(32))"`. `tests/conftest.py` sets its own test key, so tests don't need `.env`.

There is no linter, formatter, or build step configured.

## Architecture

- `app.py` — the single Flask app module; all routes live here. `/register` handles GET and POST (validation in `validate_registration()`, duplicate emails caught via the `UNIQUE` constraint, redirect to `/login`). `/login` handles GET and POST (checks the password with `check_password_hash`, shows one generic "Invalid email or password." error with status 401, and stores only `session["user_id"]` after `session.clear()`). `/logout` clears the session and redirects to `/`. The session cookie is set to `SameSite=Lax` (there are no CSRF tokens). `/login` and `/register` redirect logged-in users to `/profile`. `/profile` is protected by the `login_required` decorator (redirects to `/login` when there's no `session["user_id"]`) and renders `profile.html` from the logged-in user's own data via the helpers in `database/queries.py` (if the session's user no longer exists, it clears the session and redirects to `/login`). It takes optional `from` / `to` query parameters (ISO dates, both inclusive, either may be omitted) that filter the stats, transactions, and category breakdown: `parse_date_range()` parses and validates them, and an invalid or reversed range renders the all-time view with an error and status 400. `date_presets()` builds the "This month" / "Last 30 days" / "All time" links. Template filters `inr` (`₹1,899.00`) and `date_short` (`22 Dec 2026`) format amounts and ISO dates. The profile header has an "Add expense" button linking to `/expenses/add`. `/expenses/add` (Step 7) handles GET and POST under `login_required`: `validate_expense()` checks the form (required fields, a finite amount in ₹0.01–₹1,00,00,000 rounded to 2 places, a category from `CATEGORIES`, an ISO date stored canonically, a description of at most 200 characters) and returns the first error, which re-renders `add_expense.html` with the typed values and status 400. A valid POST calls `create_expense()` with `session["user_id"]` (never a form value) and redirects to `/profile`. The `inject_current_user` context processor puts `current_user` (the logged-in user's `name`, or `None`) into every template. `/`, `/terms`, and `/privacy` only render templates. The placeholder routes (`/expenses/<id>/edit`, `/expenses/<id>/delete`) return stub strings tagged with their Step.
- `database/db.py` — implemented in Step 1. Defines `CATEGORIES` (the allowed expense categories, used by the add-expense form and its validation) and provides `get_db()` (a SQLite connection with `row_factory` set and foreign keys enabled), `init_db()` (`CREATE TABLE IF NOT EXISTS` for every table), and `seed_db()` (sample dev data). The DB file `expense_tracker.db` is gitignored.
- `database/queries.py` — Step 5. Query helpers with no Flask imports; each opens and closes its own `get_db()` connection and works on one `user_id`. The one write helper, `create_expense(user_id, amount, category, expense_date, description)` (Step 7), inserts already-validated values and returns the new id. The read helpers are `get_user_by_id()` (name, email, initials, member_since, or `None`), `get_summary_stats()`, `get_recent_transactions(limit=10)` (newest first), and `get_category_breakdown()` (`name`, `amount`, `pct`, where the `pct` values sum to 100). The three expense helpers also take optional `start_date` / `end_date` (`datetime.date`, inclusive), applied by the private `_date_clause()`.
- `templates/` — Jinja templates. All of them extend `base.html`, which provides the navbar (it shows the user's name, linking to `/profile`, and "Sign out" when `session.user_id` is set, and "Sign in" / "Get started" otherwise), the footer (with Terms/Privacy links), and the blocks `title`, `head`, `content`, and `scripts`. Link with `url_for(...)`, not hardcoded paths.
- `static/css/style.css` — one stylesheet for the whole site. Design tokens (colors, fonts, radii, widths) are CSS variables in `:root`; reuse them instead of hardcoding values. Category colors are the `--cat-<name>` tokens, applied by `.cat-<name>` modifier classes that set `--cat` (used by `.profile-badge` and `.profile-bar`). Fonts are DM Serif Display and DM Sans from Google Fonts.
- `static/js/main.js` — empty global script loaded on every page. Page-specific JS goes in the template's `{% block scripts %}` (for example, the YouTube modal in `landing.html`).
