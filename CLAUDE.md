# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

**Spendly** — a Flask + SQLite expense tracker (currency: rupees), built as a step-by-step learning project. Much of the app is intentionally scaffolded: placeholder routes and stub files are labelled with the "Step N" in which they get implemented. When implementing a step, replace the placeholder in place rather than adding parallel code.

## Commands

```bash
source venv/bin/activate          # venv/ is local and gitignored
pip install -r requirements.txt   # flask, werkzeug, pytest, pytest-flask
python app.py                     # dev server with debug on, at http://localhost:5001 (not 5000)
pytest                            # run tests (tests/ uses a temp DB via conftest.py; never touches expense_tracker.db)
pytest tests/test_x.py::test_name # run a single test
```

There is no linter, formatter, or build step configured.

## Architecture

- `app.py` — the single Flask app module; all routes live here. `/register` handles GET and POST (validation in `validate_registration()`, duplicate emails caught via the `UNIQUE` constraint, redirect to `/login`); `/`, `/login`, `/terms`, `/privacy` only render templates. The placeholder routes (`/logout`, `/profile`, `/expenses/add`, `/expenses/<id>/edit`, `/expenses/<id>/delete`) return stub strings tagged with their Step.
- `database/db.py` — implemented in Step 1. Provides `get_db()` (a SQLite connection with `row_factory` set and foreign keys enabled), `init_db()` (`CREATE TABLE IF NOT EXISTS` for every table), and `seed_db()` (sample dev data). The DB file `expense_tracker.db` is gitignored.
- `templates/` — Jinja templates. All of them extend `base.html`, which provides the navbar, the footer (with Terms/Privacy links), and the blocks `title`, `head`, `content`, and `scripts`. Link with `url_for(...)`, not hardcoded paths.
- `static/css/style.css` — one stylesheet for the whole site. Design tokens (colors, fonts, radii, widths) are CSS variables in `:root`; reuse them instead of hardcoding values. Fonts are DM Serif Display and DM Sans from Google Fonts.
- `static/js/main.js` — empty global script loaded on every page. Page-specific JS goes in the template's `{% block scripts %}` (for example, the YouTube modal in `landing.html`).

## Known gaps

- `login.html` contains a form that `POST`s to `/login` and renders an optional `error` variable. The route currently accepts only `GET`, so Step 3 has to add `methods=["GET", "POST"]` and pass `error` back to the template.
- The login form hardcodes `action="/login"` instead of using `url_for`.
- There is no session or auth handling yet, so the navbar always shows the "Sign in" and "Get started" links. `app.secret_key` is also unset, so it has to be configured before Flask `session` will work.
