# Spec: Delete Expense

## Overview
Step 9 lets a logged-in user remove an expense they recorded by mistake. Steps 7
and 8 made it possible to add and correct expenses, but a duplicate or a mistaken
entry still can't be removed, and it keeps counting towards the totals. This step
replaces the `/expenses/<id>/delete` placeholder with a two-step flow: `GET`
shows a confirmation page with the expense's details, and `POST` deletes the row
and redirects to `/profile`. Each row in the profile's transaction history gets a
"Delete" link next to "Edit". Deleting can't be undone, so it never happens on a
plain `GET` or link click: only the confirmation form's `POST` deletes, and the
existing `SameSite=Lax` session cookie stops other sites from making that `POST`
on the user's behalf. Like Step 8, the expense id comes from the URL, so the same
ownership rule applies: another user's expense and a missing one both give 404.
This is the last of the expense placeholders.

## Depends on
- Step 1: Database setup (`expenses` table)
- Step 3: Login / Logout (`session["user_id"]`, `login_required`)
- Step 4: Profile page UI (the transaction table in `templates/profile.html`)
- Step 5: Profile backend (`database/queries.py`, `get_recent_transactions()` rows carry `id`)
- Step 6: Profile date filter (totals must stay correct with and without `from` / `to`)
- Step 8: Edit expense (`get_expense()`, the 404 ownership pattern, the profile's actions column and `.profile-edit` / `.visually-hidden` styles)

## Routes
The placeholder `/expenses/<int:id>/delete` route is replaced in place (keep the
endpoint name `delete_expense`, so `url_for('delete_expense', id=...)` works):
- `GET /expenses/<int:id>/delete` — show a confirmation page with the expense's date, description, category, and amount — logged-in, owner only
- `POST /expenses/<int:id>/delete` — delete the expense, redirect to `/profile` — logged-in, owner only

Behaviour:
| Input | Result |
|---|---|
| not logged in (GET or POST) | redirect to `/login`, nothing deleted |
| id doesn't exist, or belongs to another user (GET or POST) | status 404, nothing deleted (same response for both, so other users' expense ids aren't revealed) |
| GET, owner | 200, confirmation page; nothing deleted |
| POST, owner | the row is deleted, 302 redirect to `/profile` |
| POST for an expense already deleted (second submit, or deleted in another tab) | 404 |

`user_id` always comes from the session and the expense id only from the URL.
Any `user_id` or `id` field in the posted form is ignored. The POST needs no form
fields.

## Database changes
No database changes. Checked against `database/db.py`: `expenses` has `id` and
`user_id`. No other table references `expenses`, so a delete can't break a
foreign key. This is a hard delete; there is no soft-delete column, and this
step doesn't add one.

## Templates
- **Create:**
  - `templates/delete_expense.html` — extends `base.html`. It uses the same card
    layout as `expense_form.html` (reuse its classes). Heading "Delete expense",
    the line "This can't be undone.", and a summary of the expense: date
    (`date_short`), description (or the category when there is none), category
    badge (`.profile-badge cat-<name>`, as on the profile), and amount (`inr`).
    It has a `<form method="POST" action="{{ url_for('delete_expense', id=expense.id) }}">`
    with one submit button, "Delete expense", styled as a danger button, and a
    "Cancel" link to `url_for('profile')`. Don't add JavaScript.
- **Modify:**
  - `templates/profile.html` — in the existing actions cell, add a "Delete" link
    to `url_for('delete_expense', id=t.id)` after "Edit". Its `aria-label` names
    the expense the same way the Edit link does ("Delete Groceries, 02 Dec 2026").

## Files to change
- `app.py`
  - Replace the placeholder with a GET/POST route under `login_required`. Load
    the expense with `get_expense(session["user_id"], id)` first and
    `abort(404)` when it's `None` (for both methods). GET renders
    `delete_expense.html` with `expense`. POST calls
    `remove_expense(session["user_id"], id)`, calls `abort(404)` if it returns
    `False` (the row was deleted between the check and the delete), and
    otherwise redirects to `/profile`.
  - Import `remove_expense`. The helper isn't named `delete_expense` because
    that would clash with the view function. Routes and helpers already pair
    up the same way: `add_expense`/`create_expense`, `edit_expense`/`update_expense`.
  - Remove the now-empty "Placeholder routes" section header.
- `database/queries.py` — add `remove_expense(user_id, expense_id)` to the
  writes section: `DELETE FROM expenses WHERE id = ? AND user_id = ?`, commit,
  and return `cursor.rowcount == 1`. Ownership is enforced in the SQL itself, as
  in `update_expense()`.
- `templates/profile.html` — the Delete link
- `static/css/style.css` — a danger submit button built from the `--danger*`
  tokens (e.g. `.btn-danger`, matching `.btn-submit`'s size and shape, with
  hover and `:focus-visible` states), the delete-link style (reuse or extend
  `.profile-edit` so both links share one rule, coloured with `--danger`), and
  spacing between the two links in `.profile-actions`
- `CLAUDE.md` — document the delete route (GET confirm and POST delete, 404
  ownership rule), `remove_expense()`, the new template, and the profile's
  Delete links. Remove the placeholder-route sentence.

## Files to create
- `templates/delete_expense.html`
- `tests/test_09-delete-expense.py`

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only. The id and user_id go into the SQL as `?` parameters.
- Passwords hashed with werkzeug (auth doesn't change in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No inline styles in the templates. Link with `url_for(...)`, never hardcoded paths.
- Only `POST` deletes. `GET` never changes data, and the profile's Delete link
  goes to the confirmation page, never straight to a delete.
- Every query that reads or deletes an expense by id also filters on
  `user_id = ?` taken from the session. A non-owned expense and a missing one
  both give 404 with the same body.
- `database/queries.py` stays free of Flask imports.
- After a successful delete, redirect (Post/Redirect/Get).
- Writes rely on the existing `SameSite=Lax` session cookie. CSRF tokens, undo,
  soft delete, bulk delete, and flash messages are out of scope.
- Build in vertical slices, in the order given in "Implementation order".
  Each slice goes all the way through: route, then logic, then template, then
  a test, then a check in the running app. It must work end to end before
  the next slice starts. Never build horizontally, for example by writing every
  route first and then every controller, or by leaving all testing until the end.

## Implementation order (vertical slices)

The test harness already has what this feature needs: the `app` fixture with a
temporary seeded DB in `tests/conftest.py`, and the `client` fixture plus
`login()`, `register_and_login()`, `fetch_expense()`, `count_expenses()`, and
`groceries_id()` helpers in `tests/test_08-edit-expense.py` (copy the ones you
need into the new test file). No Slice 0 is needed. The demo user's seeded total
is ₹4,999.00 over 8 expenses. "Groceries" is ₹450.00 Food, and "Dinner with
friends" (₹280.00) is the other Food expense.

### Slice 1 — Confirmation page (owner only)
- **Route:** `GET /expenses/<int:id>/delete` with `login_required`
- **Logic:** `get_expense(user_id, id)`, then `abort(404)` on `None`, then render the page
- **Template:** create `delete_expense.html`. Add the profile's Delete links.
- **Test:**
  - logged out → 302 to `/login`
  - owner → 200. The page shows "Delete expense", "Groceries", "₹450.00", "Food", and the date, and has a form with `method="POST"` posting to `/expenses/<id>/delete` and a Cancel link to `/profile`
  - an expense with a `NULL` description shows its category, not "None"
  - GET deletes nothing (expense count unchanged)
  - another user's expense id → 404. A missing id (e.g. 999999) → 404, with the same body.
  - `/profile` has a link to `/expenses/<id>/delete` for each listed transaction, each with an `aria-label` starting "Delete "
- **Checkpoint:** log in as demo@spendly.com and click Delete on "Groceries". The confirmation shows its details, and Cancel goes back to the profile with nothing removed. Change the id in the URL to 999999 and check you get a 404.

### Slice 2 — Delete (happy path)
- **Route:** `POST /expenses/<int:id>/delete`
- **Logic:** `remove_expense(session["user_id"], id)`, then redirect to `/profile`
- **Template:** none
- **Test:**
  - `remove_expense` deletes only the target row and returns `True`. Called with another user's id, it returns `False` and deletes nothing. Called with a missing id, it returns `False`.
  - deleting "Groceries" → 302 to `/profile`. The profile shows ₹4,549.00 total, 7 transactions, no "Groceries" row, and Food still in the breakdown (from "Dinner with friends").
  - a posted `user_id` or `id` field is ignored: only the URL's expense is deleted
  - posting the same delete again → 404
- **Checkpoint:** delete "Groceries" in the browser and land on the profile with the new total. Refresh and check nothing else changes. Use the browser's back button and resubmit, and check you get a 404, not a 500.

### Slice 3 — Ownership and access on POST
- **Route:** `POST /expenses/<int:id>/delete` from a user who isn't the owner, or with nobody logged in
- **Logic:** none new. The `get_expense` check gives 404 before any delete.
- **Template:** none
- **Test:** logged out, POST → 302 to `/login` and the row still exists. A second user POSTing to the demo's expense id → 404 and the row still exists. POSTing to 999999 → 404. In each case the expense count is unchanged.
- **Checkpoint:** run `curl -b <cookie of a second user> -X POST http://localhost:5001/expenses/<demo id>/delete`. It returns 404 and the demo profile is unchanged.

### Slice 4 — Works with the date filter
- **Route:** no change
- **Logic:** none
- **Template:** none
- **Test:** deleting an expense lowers the `?from=&to=` view's total and count when the range includes the expense's date, and leaves a range that excludes it unchanged
- **Checkpoint:** filter the profile to "This month", delete one row via its Delete link, and check the filtered total drops by that amount

### Slice 5 — Styling
- **Route:** no change
- **Logic:** none
- **Template:** class names only
- **Test:** the "no inline styles or hex" checks cover `delete_expense.html` and `profile.html`
- **Checkpoint:** the Delete link sits next to Edit in the table and is clearly marked as destructive (`--danger`). The danger button has hover and visible focus states. The confirmation page and the profile table fit at phone width with no horizontal page scroll.

### Slice 6 — Wrap-up
- Update `CLAUDE.md` as listed under "Files to change"
- Run the full `pytest` suite. Everything passes, including the Step 2–8 tests.
- Go through every item in the Definition of done in the running app

## Definition of done
- [ ] Each row of the profile's transaction history has a "Delete" link to `/expenses/<id>/delete` next to "Edit", with an accessible label naming the expense
- [ ] `/expenses/<id>/delete` redirects to `/login` when logged out, for both GET and POST, and deletes nothing
- [ ] Opening the Delete link shows a confirmation page with the expense's date, description, category, and amount, and deletes nothing
- [ ] Cancel on the confirmation page returns to `/profile` with the expense still there
- [ ] Confirming the delete of the demo user's "Groceries" redirects to `/profile`, which shows ₹4,549.00 total and 7 transactions, with no "Groceries" row
- [ ] Resubmitting the same delete gives a 404, not a 500
- [ ] Another user's expense id and a nonexistent id both give 404 for GET and POST, and the other user's expense is never deleted
- [ ] The profile's date-filtered totals reflect the deletion
- [ ] Add (Step 7) and edit (Step 8) still work as before
- [ ] No hardcoded hex colours or inline styles were added, and the confirmation page and profile table fit at phone width
- [ ] `pytest` passes in full
