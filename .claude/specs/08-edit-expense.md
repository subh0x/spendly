# Spec: Edit Expense

## Overview
Step 8 lets a logged-in user correct an expense they already recorded. Step 7
made it possible to add expenses, but a typo in the amount, a wrong category,
or a wrong date can't be fixed. This step replaces the `/expenses/<id>/edit`
placeholder with a real form: `GET` shows the expense's current values, and
`POST` validates the input with the same `validate_expense()` used by Step 7,
updates the row, and redirects to `/profile`. Each row in the profile's
transaction history gets an "Edit" link. This is the first route that takes
an expense id from the URL, so it is also the first place the app has to check
that an expense belongs to the logged-in user before showing or changing it.
Deleting stays a placeholder for Step 9.

## Depends on
- Step 1: Database setup (`expenses` table, `CATEGORIES`)
- Step 3: Login / Logout (`session["user_id"]`, `login_required`)
- Step 4: Profile page UI (the transaction table in `templates/profile.html`)
- Step 5: Profile backend (`database/queries.py`, `get_recent_transactions()`)
- Step 6: Profile date filter (edited dates must stay canonical `YYYY-MM-DD`)
- Step 7: Add expense (`validate_expense()`, `render_expense_form()`, `templates/add_expense.html`)

## Routes
The placeholder `/expenses/<int:id>/edit` route is replaced in place (keep the
endpoint name `edit_expense`, so `url_for('edit_expense', id=...)` works):
- `GET /expenses/<int:id>/edit` — show the form pre-filled with the expense's current values — logged-in, owner only
- `POST /expenses/<int:id>/edit` — validate, update the expense, redirect to `/profile` — logged-in, owner only

Behaviour:
| Input | Result |
|---|---|
| not logged in (GET or POST) | redirect to `/login`, nothing changed |
| id doesn't exist, or belongs to another user (GET or POST) | status 404, nothing changed (same response for both, so ids of other users' expenses aren't revealed) |
| valid form | the row is updated, 302 redirect to `/profile` |
| invalid form | status 400 with the same messages and order as Step 7, form re-filled with the typed values, row unchanged |

`user_id` always comes from the session. Any `user_id` or `id` field in the
form is ignored; the expense id comes only from the URL.

## Database changes
No database changes. Checked against `database/db.py`: `expenses` already has
`id`, `user_id`, `amount`, `category`, `date`, and `description`. There is no
`updated_at` column, and this step doesn't add one.

## Templates
- **Create:** none. The add form is generalised instead of copied (see Modify).
- **Modify:**
  - `templates/add_expense.html` → rename to `templates/expense_form.html` and
    use it for both add and edit. The route passes `heading`, `subtitle`,
    `action` (the form's `url_for(...)`), and `submit_label`; everything else
    (fields, labels, error alert, Cancel link to `url_for('profile')`) stays
    as in Step 7. Add: "Add an expense" / "Save expense"; edit: "Edit expense" /
    "Save changes". The `<title>` block uses `heading`.
  - `templates/profile.html` — add a last column to the transaction table
    (header `<th scope="col"><span class="visually-hidden">Actions</span></th>`
    or an equivalent accessible label) with an "Edit" link per row to
    `url_for('edit_expense', id=t.id)`. The link has an `aria-label` naming the
    expense (e.g. "Edit Lunch, 22 Dec 2026") so screen-reader users can tell
    the links apart. If no visually-hidden helper class exists in
    `style.css`, add one.

## Files to change
- `app.py`
  - Replace the `/expenses/<int:id>/edit` placeholder with a GET/POST route
    under `login_required`. Load the expense with
    `get_expense(session["user_id"], id)`; `abort(404)` when it's `None`.
    GET renders the form from the stored values (keys `amount`, `category`,
    `date`, `description` matching the form field names; `description` `None`
    shows as empty). POST runs `validate_expense(request.form)`; on an error
    re-render with status 400; otherwise call `update_expense(...)` and
    redirect to `/profile`.
  - Generalise `render_expense_form(form, error=None)` to take the
    per-mode values (`heading`, `subtitle`, `action`, `submit_label`) and
    render `expense_form.html`; update the `add_expense` route to pass the
    add values. Keep the single 400-on-error rule there.
  - Update `validate_expense()`'s docstring: it serves both add and edit, and
    its values feed `create_expense()` or `update_expense()`.
  - Import `abort` from `flask` and the two new query helpers.
- `database/queries.py`
  - Add `get_expense(user_id, expense_id)` → `{id, amount, category, date,
    description}` or `None`, selecting `WHERE id = ? AND user_id = ?`.
  - Add `update_expense(user_id, expense_id, amount, category, expense_date,
    description)` → `True` if a row was updated, using
    `UPDATE ... WHERE id = ? AND user_id = ?` and `cursor.rowcount == 1`.
    Ownership is enforced in the SQL itself, not only in the route.
  - Add `id` to the dicts returned by `get_recent_transactions()` (select
    `id` too) so the profile can link each row.
- `templates/add_expense.html` → `templates/expense_form.html` (rename via `git mv`)
- `templates/profile.html` — the Edit column
- `static/css/style.css` — Edit-link styling in the table (and a
  `.visually-hidden` helper if missing), built from the tokens
- `tests/test_add_expense.py`, `tests/test_07-add-expense-from-profile.py` —
  point their template-path checks at `expense_form.html`
- `tests/test_backend_connection.py` — `test_recent_transactions_newest_first`
  asserts the exact key set; add `"id"`
- `CLAUDE.md` — document the edit route, the shared form template, the new
  query helpers, the `id` in transactions, and the profile's Edit links;
  remove `/expenses/<id>/edit` from the placeholder list

## Files to create
- `tests/test_edit_expense.py` — tests for this step

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only. The id and user_id go into the SQL as `?` parameters.
- Passwords hashed with werkzeug (auth doesn't change in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No inline styles in the templates; link with `url_for(...)`, never hardcoded paths
- Reuse `validate_expense()` unchanged in behaviour. Don't write a second
  validator or a second form template.
- Every query that reads or writes an expense by id also filters on
  `user_id = ?` from the session. A non-owned and a missing expense both
  give 404 with the same body.
- `database/queries.py` stays free of Flask imports; helpers receive clean values only.
- Validate on the server even though the inputs have `required`, `min`, and `maxlength`.
- After a successful save, redirect (Post/Redirect/Get).
- Writes rely on the existing `SameSite=Lax` session cookie; CSRF tokens stay out of scope.
- Build in vertical slices, in the order given in "Implementation order".
  Each slice goes all the way through: route, then logic, then template, then
  a test, then a check in the running app. It must work end to end before
  the next slice starts. Never build horizontally, for example by writing every
  route first and then every controller, or by leaving all testing until the end.

## Implementation order (vertical slices)

The test harness already has what this feature needs: the `app` fixture with
a temporary seeded DB in `tests/conftest.py`, and the `client` fixture plus
the `login()` helper pattern in `tests/test_add_expense.py`. No Slice 0 is
needed. Tests that need a second user register one through `/register` (or
insert via `get_db()`), then log in as them. The demo user's seeded total is
₹4,999.00 over 8 expenses; "Groceries" is ₹450.00 Food.

### Slice 1 — Shared form template (refactor, no behaviour change)
- **Route:** `GET/POST /expenses/add` unchanged in behaviour
- **Logic:** generalise `render_expense_form()`; add route passes add-mode values
- **Template:** `git mv add_expense.html expense_form.html`; replace the hardcoded heading, subtitle, action, and button text with the passed values
- **Test:** update the two template-path references; the full Step 7 suite stays green unchanged otherwise
- **Checkpoint:** `/expenses/add` looks and works exactly as before; adding an expense still lands on the profile

### Slice 2 — Show the edit form (owner only)
- **Route:** `GET /expenses/<int:id>/edit` with `login_required`
- **Logic:** `get_expense(user_id, id)`; `abort(404)` on `None`; render the form from the stored values
- **Template:** the profile's Edit column and links (needs `id` from `get_recent_transactions()`)
- **Test:**
  - `get_expense` returns the row for its owner and `None` for another user and for a missing id
  - `get_recent_transactions` rows include `id` (update the key-set assertion)
  - logged out → 302 to `/login`
  - owner → 200, form posts to `/expenses/<id>/edit`, shows the stored amount, the stored category `selected`, the stored date, the description, "Edit expense", and "Save changes"
  - an expense with a `NULL` description renders an empty description field (not "None")
  - another user's expense id → 404; a missing id (e.g. 999999) → 404, with the same body
  - `/profile` has a link to `/expenses/<id>/edit` for each listed transaction, each with an `aria-label`
- **Checkpoint:** log in as demo@spendly.com, click Edit on "Groceries", and check the form shows ₹450 / Food / its date / "Groceries". Change the URL id to 999999 and check you get a 404.

### Slice 3 — Save a valid edit (happy path)
- **Route:** `POST /expenses/<int:id>/edit`
- **Logic:** `validate_expense()` then `update_expense(session["user_id"], id, **values)` then redirect to `/profile`
- **Template:** none
- **Test:**
  - `update_expense` changes only the target row and returns `True`; called with another user's id it returns `False` and changes nothing
  - changing "Groceries" to 500 / Shopping / "Weekly groceries" → 302 to `/profile`; the profile shows "Weekly groceries", ₹5,049.00 total, still 8 transactions, and no "Groceries" row; the expense count in the DB is unchanged
  - clearing the description stores `NULL`
  - `user_id` and `id` fields in the form are ignored: the row keeps its owner and only the URL's expense changes
  - another user POSTing to the demo's expense id → 404 and the row is unchanged
- **Checkpoint:** edit "Groceries" in the browser, land on the profile with the new values and total; refresh and check nothing else changes.

### Slice 4 — Validation errors
- **Route:** `POST /expenses/<int:id>/edit` with bad input
- **Logic:** none new; the route re-renders with status 400 and doesn't update
- **Template:** the existing error alert; fields keep the typed values (not the stored ones)
- **Test:** representative cases return 400 with the Step 7 message and leave the row unchanged: missing amount, amount `nan`, `0.001`, category `Groceries`, date `2026-13-01`, a 201-character description. After an error the typed description is in the form and the action still points at `/expenses/<id>/edit`. Logged out, POST redirects to `/login` and changes nothing.
- **Checkpoint:** `curl -b <cookie>` a POST with `amount=nan` to an owned expense → 400 with the message, never a 500; to a non-owned id → 404.

### Slice 5 — Works with the date filter
- **Route:** no change
- **Logic:** none
- **Template:** none
- **Test:** moving an expense's date to a past year removes it from the current-month view and shows it on `/profile?from=<that day>&to=<that day>`; the date is stored exactly as posted in canonical form.
- **Checkpoint:** edit an expense's date to last year, filter the profile to that day, and check it is the only row.

### Slice 6 — Styling
- **Route:** no change
- **Logic:** none
- **Template:** class names only
- **Test:** the "no inline styles or hex" checks cover `expense_form.html` and `profile.html`
- **Checkpoint:** the Edit links fit the table's look, use only tokens, have a visible focus state, and the table still fits at phone width with no horizontal page scroll.

### Slice 7 — Wrap-up
- Update `CLAUDE.md` as listed under "Files to change"
- Run the full `pytest` suite. Everything is green, including the Step 2–7 tests.
- Go through every item in the Definition of done in the running app

## Definition of done
- [ ] Each row of the profile's transaction history has an "Edit" link to `/expenses/<id>/edit`, with an accessible label naming the expense
- [ ] `/expenses/<id>/edit` redirects to `/login` when logged out, for both GET and POST
- [ ] The edit form opens pre-filled with the expense's current amount, category, date, and description (empty when there is none), headed "Edit expense" with a "Save changes" button
- [ ] Editing the demo user's "Groceries" to ₹500 / Shopping / "Weekly groceries" redirects to `/profile`, which shows the new row, ₹5,049.00 total, and still 8 transactions
- [ ] Refreshing the profile after saving changes nothing further
- [ ] Invalid input shows the same messages as the add form with status 400, keeps the typed values, and leaves the stored expense unchanged
- [ ] Another user's expense id and a nonexistent id both give 404 for GET and POST, and the other user's expense is never changed
- [ ] An edited date is picked up by the Step 6 date filter
- [ ] `/expenses/add` still works exactly as in Step 7, using the shared `expense_form.html`
- [ ] No hardcoded hex colours or inline styles were added, and the profile table and form fit at phone width
- [ ] `pytest` passes in full
