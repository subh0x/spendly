# Spec: Add Expense from Profile

## Overview
Step 7 lets a logged-in user record a new expense. Until now every expense on
the profile page came from `seed_db()`, so the app could show spending but
never take any in. This step replaces the `/expenses/add` placeholder with a
real form: `GET /expenses/add` shows it, and `POST /expenses/add` validates the
input, saves one row in `expenses` for the logged-in user, and redirects to
`/profile`, where the new expense appears in the stats, the transaction
history, and the category breakdown. The profile page gets an "Add expense"
button that links to the form, so adding an expense starts from the profile.
This is the first route that writes expense data, so it is also the first
place the app has to validate amounts, categories, and dates from the user.
Editing and deleting stay as placeholders for Steps 8 and 9.

## Depends on
- Step 1: Database setup (`expenses` table, `CATEGORIES` in `database/db.py`)
- Step 3: Login / Logout (`session["user_id"]`, the `login_required` decorator)
- Step 4: Profile page UI (`templates/profile.html` and the `.profile-*` styles)
- Step 5: Profile backend (`database/queries.py`, where the new insert helper goes)
- Step 6: Profile date filter (the page must keep working with and without `from` / `to`)

## Routes
The placeholder `/expenses/add` route is replaced in place (keep the endpoint
name `add_expense`, so `url_for('add_expense')` works):
- `GET /expenses/add` — show the add-expense form, with the date pre-filled to today — logged-in
- `POST /expenses/add` — validate, insert the expense for `session["user_id"]`, redirect to `/profile` — logged-in

Behaviour:
| Input | Result |
|---|---|
| not logged in (GET or POST) | redirect to `/login`, nothing saved |
| valid form | one row inserted, 302 redirect to `/profile` |
| missing amount, category, or date | status 400, "Amount, category and date are required.", form re-filled |
| amount not a number, `nan`, `inf`, `<= 0` after rounding to 2 places (e.g. `0.001`), or `> 10,000,000` | status 400, "Please enter an amount between ₹0.01 and ₹1,00,00,000." |
| category not in `CATEGORIES` | status 400, "Please choose a valid category." |
| date that doesn't parse as ISO `YYYY-MM-DD` | status 400, "Please enter a valid date." |
| description longer than 200 characters | status 400, "Description must be 200 characters or fewer." |

`user_id` always comes from the session, never from the form.

## Database changes
No database changes. Checked against `database/db.py`: `expenses` already has
`user_id INTEGER NOT NULL REFERENCES users(id)`, `amount REAL NOT NULL`,
`category TEXT NOT NULL`, `date TEXT NOT NULL`, `description TEXT`, and
`created_at` with a default. The allowed categories already exist as the
`CATEGORIES` tuple in `database/db.py`, and the form and the validation both
use it, so the list is defined in one place.

## Templates
- **Create:** `templates/add_expense.html` — extends `base.html`. A card with a
  `<form method="post" action="{{ url_for('add_expense') }}">` containing:
  - Amount: `<input type="number" name="amount" step="0.01" min="0.01" required>`, labelled "Amount (₹)"
  - Category: `<select name="category" required>` built by looping over `categories` (passed from the route), with the submitted value selected after an error
  - Date: `<input type="date" name="date" required>`, defaulting to today
  - Description: `<input type="text" name="description" maxlength="200">`, optional
  - An error message with `role="alert"` (reuse `.auth-error`) when the route passes `error`
  - A "Save expense" submit button (`.btn-primary`) and a "Cancel" link back to `url_for('profile')`
  - Every input has a `<label for=...>`; reuse `.form-input` for the fields
- **Modify:** `templates/profile.html` — add an "Add expense" link styled as a
  button (`.btn-primary`) in the profile header, pointing to `url_for('add_expense')`

## Files to change
- `app.py` — replace the `/expenses/add` placeholder with the GET/POST route
  under `login_required`. Add `validate_expense(form)`, which returns
  `(values, error)`: the cleaned values (`amount` as a float rounded to 2
  places, `category`, `date` as an ISO string, `description` with whitespace
  collapsed or `None` when blank) or the first error message. Import
  `CATEGORIES` from `database.db` and `create_expense` from `database.queries`.
- `database/queries.py` — add `create_expense(user_id, amount, category,
  expense_date, description)`, a parameterised `INSERT` that commits and
  returns the new id. Update the module docstring, which currently says the
  helpers are read-only.
- `templates/profile.html` — the "Add expense" button
- `static/css/style.css` — layout for the add-expense card and the header
  button (`.expense-form*` and a `.profile-header` tweak), built from the tokens
- `CLAUDE.md` — document `/expenses/add`, `validate_expense()`, and `create_expense()`

## Files to create
- `templates/add_expense.html` — the form page
- `tests/test_add_expense.py` — tests for this step

## New dependencies
No new dependencies. Amounts are parsed with `float()` plus `math.isfinite`,
and dates with `datetime.date.fromisoformat`.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only. All values go into the `INSERT` as `?` parameters.
- Passwords hashed with werkzeug (auth doesn't change in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No inline styles in the templates
- Link with `url_for(...)`, never hardcoded paths
- `user_id` comes only from `session["user_id"]`. Ignore any `user_id` sent in the form.
- `database/queries.py` stays free of Flask imports. The route does all
  parsing and validation; `create_expense` receives clean values only.
- Validate on the server even though the inputs have `required`, `min`, and
  `maxlength` attributes. Browser checks are a convenience, not a guarantee.
- Reject `nan` and `inf` explicitly: `float("nan")` and `float("inf")` parse
  without error, and `nan` compares false with everything, so a plain
  `0 < amount <= limit` check does not catch it.
- Normalise the parsed date with `.isoformat()` before saving, so the stored
  text stays canonical `YYYY-MM-DD` and the Step 6 date filter keeps
  comparing it correctly. Future dates are allowed (the seed data already has some).
- On a validation error, re-render the form with status 400 and keep the
  values the user typed, so they don't have to start over.
- After a successful save, redirect (Post/Redirect/Get) so a page refresh
  doesn't submit the expense twice.
- Set `app.config["SESSION_COOKIE_SAMESITE"] = "Lax"` explicitly. This is the
  first route that writes user data, and the app has no CSRF tokens, so the
  session cookie must not be sent on cross-site POSTs. (A full CSRF token
  setup is out of scope for this step.)
- Build in vertical slices, in the order given in "Implementation order".
  Each slice goes all the way through: route, then logic, then template, then
  a test, then a check in the running app. It must work end to end before
  the next slice starts. Never build horizontally, for example by writing every
  route first and then every controller, or by leaving all testing until the end.

## Implementation order (vertical slices)

The test harness already has what this feature needs: the `app` fixture with a
temporary seeded DB in `tests/conftest.py`, and the `client` fixture plus
`login()` helper pattern used in `tests/test_profile.py`. Copy that pattern
into `tests/test_add_expense.py`. No Slice 0 is needed. The demo user's
seeded total is ₹4,999.00 over 8 expenses.

### Slice 1 — Show the form (logged in only)
- **Route:** `GET /expenses/add` with `login_required`
- **Logic:** pass `categories=CATEGORIES` and `today=date.today().isoformat()` to the template
- **Template:** create `add_expense.html` with the four fields, labels,
  "Save expense", and "Cancel". Add the "Add expense" button to the profile header.
- **Test:**
  - logged out, `GET /expenses/add` redirects to `/login`
  - logged in, it returns 200 and contains every category in `CATEGORIES`
    as an `<option>`, the date input's value is today, and the form posts to `/expenses/add`
  - `/profile` contains a link to `/expenses/add`
  - the template has no inline styles or hex colours
- **Checkpoint:** log in as demo@spendly.com, click "Add expense" on the
  profile, and check the form renders with today's date. Visit
  `/expenses/add` in a private window and check it redirects to `/login`.

### Slice 2 — Save a valid expense (happy path)
- **Route:** `POST /expenses/add`
- **Logic:** `validate_expense` for valid input only for now, then
  `create_expense(session["user_id"], ...)`, then redirect to `/profile`
- **Template:** none beyond Slice 1
- **Test:**
  - `create_expense` inserts a row and returns its id; the row has the given
    values and the right `user_id`
  - posting amount `250`, category `Food`, today's date, description `Lunch`
    returns 302 to `/profile`; the profile then shows "Lunch", ₹5,249.00 total, and 9 transactions
  - an empty description is stored as `NULL` (the table shows "—")
  - a `user_id` field in the form is ignored: the row belongs to the logged-in user
  - the new expense shows on the second user's profile only if they added it (isolation)
- **Checkpoint:** add ₹250 "Lunch" (Food) in the browser and check you land on
  the profile with the row in the history (in date order), total ₹5,249.00, and the Food bar
  updated. Refresh the page and check no duplicate is added.

### Slice 3 — Validation errors
- **Route:** `POST /expenses/add` with bad input
- **Logic:** `validate_expense` returns the first error, in the order of the
  table under "Routes". The route re-renders the form with status 400 and
  inserts nothing.
- **Template:** the `role="alert"` error message; the fields keep the
  submitted amount, category, date, and description
- **Test:** each case returns 400 with its message and leaves the expense
  count unchanged:
  - missing amount, missing category, missing date
  - amount `abc`, `0`, `-5`, `nan`, `inf`, `10000001`, `0.001`
  - category `Groceries` (not in `CATEGORIES`)
  - date `2026-13-01` and `not-a-date`
  - a 201-character description
  - after an error the submitted description and category are still in the form
  - logged out, `POST /expenses/add` redirects to `/login` and saves nothing
- **Checkpoint:** use `curl -b <cookie>` (the browser's own checks would
  block some of these) to post `amount=nan` and `category=Groceries`. Each
  returns 400 with a message, never a 500.

### Slice 4 — Works with the date filter
- **Route:** no change
- **Logic:** none; this slice checks that saved dates fit the Step 6 filter
- **Template:** none
- **Test:** an expense saved with a date in a past year appears on
  `/profile?from=<that day>&to=<that day>` and not in the current-month view.
  A date posted as `2026-12-01` is stored exactly as `2026-12-01`.
- **Checkpoint:** add an expense dated last year, then filter the profile to
  that day and check it is the only row shown.

### Slice 5 — Styling
- **Route:** no change
- **Logic:** none
- **Template:** class names only
- **Test:** the existing "no inline styles or hex" checks stay green
- **Checkpoint:** the form card and the header button match the profile's
  look, use only the tokens, and fit at phone width with no horizontal scroll.

### Slice 6 — Wrap-up
- Set `SESSION_COOKIE_SAMESITE = "Lax"` if it isn't set yet, with a test that
  checks the config value
- Update `CLAUDE.md`: `/expenses/add` (GET/POST, `login_required`,
  validation in `validate_expense()`, redirect to `/profile`), the
  `create_expense()` write helper in `database/queries.py` (and that the
  module is no longer read-only), and the profile's "Add expense" button.
  Remove `/expenses/add` from the list of placeholder routes.
- Run the full `pytest` suite. Everything is green, including the Step 2–6 tests.
- Go through every item in the Definition of done in the running app

## Definition of done
- [ ] The profile page has an "Add expense" button that opens `/expenses/add`
- [ ] `/expenses/add` redirects to `/login` when logged out, for both GET and POST
- [ ] The form shows amount, category (all 7 categories), date (today by default), and an optional description, each with a label
- [ ] Saving ₹250 / Food / today / "Lunch" as the demo user redirects to `/profile`, which then shows "Lunch" in the history (in date order; the seed has expenses dated after today), ₹5,249.00 total, and 9 transactions
- [ ] Refreshing the profile after saving does not add the expense again
- [ ] Missing fields, a non-numeric, zero, negative, `nan`, `inf`, or too-large amount, an unknown category, a bad date, and a too-long description each show a clear message with status 400, keep the typed values, and save nothing
- [ ] An expense is always saved for the logged-in user, never for a `user_id` sent in the form, and never appears on another user's profile
- [ ] A saved expense is picked up by the Step 6 date filter for its date
- [ ] The session cookie is set with `SameSite=Lax`
- [ ] No hardcoded hex colours or inline styles were added, and the form fits at phone width
- [ ] `pytest` passes in full
