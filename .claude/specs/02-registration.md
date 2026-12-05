# Spec: Registration

## Overview
Step 2 makes the existing "Create account" form work. The `/register` route
currently only renders `register.html`, and the form POSTs to a route that
rejects POST. This step accepts the submission and checks it on the server.
If it passes, the app stores a new row in `users` with a werkzeug password
hash and sends the user to the login page. The page must look and behave
like the existing Sign in page (`login.html`): same layout, card, form
controls, error banner, and footer link. Signing in, sessions, and logout
come in Step 3, so this step does not log the user in and does not need
`app.secret_key`.

## Depends on
- Step 1 (Database setup): `get_db()`, `init_db()`, and the `users` table
  (`email TEXT NOT NULL UNIQUE`) in `database/db.py`, which is already merged.

## Routes
- `GET /register` — render the registration form (already exists, unchanged) — public
- `POST /register` — check the input, create the user, and redirect to
  `url_for('login')` on success. On failure, show the form again with `error`
  set and status 400 — public

The POST is added to the existing `register()` view with
`methods=["GET", "POST"]`. Do not create a second view.

## Database changes
No database changes. `users(id, name, email UNIQUE, password_hash, created_at)`
in `database/db.py` already holds everything this step needs. Confirm
password is checked only in the request and is never stored.

## Templates
- **Create:** none. Do not create a new auth layout or partial. `login.html`
  already sets the pattern, and `register.html` already follows it.
- **Modify:** `templates/register.html`. Keep the exact structure and classes
  shared with `login.html`: `auth-section` > `auth-container` > `auth-header`
  (`auth-title`, `auth-subtitle`) > `auth-card` (`auth-error`, `form-group`,
  `form-input`, `btn-submit`) > `auth-switch`.
  - Change `action="/register"` to `action="{{ url_for('register') }}"`.
  - Add a **Confirm password** field after Password. Use the same
    `form-group` / `label` / `form-input` markup, with `id` and `name` set to
    `confirm_password` and the placeholder "Re-enter your password".
  - Add `value="{{ name or '' }}"` and `value="{{ email or '' }}"` so the
    entered name and email stay filled in after an error. Never put either
    password back in the form.
  - Browser-side hints that match the server rules:
    - name: `maxlength="100"`, `autocomplete="name"`
    - email: `maxlength="254"`, `autocomplete="email"`
    - password: `minlength="8"`, `maxlength="128"`, `autocomplete="new-password"`
    - confirm password: `minlength="8"`, `maxlength="128"`, `autocomplete="new-password"`
  - Add `role="alert"` to the `auth-error` div, so screen readers announce
    the error.
- **Modify:** `templates/login.html`. Add `role="alert"` to its `auth-error`
  div too, so the two pages stay the same. Make no other login changes,
  because login is Step 3.

## Files to change
- `app.py` — add POST handling to `register()`, plus a small
  `validate_registration(...)` function in the same module. Also import
  `re`, `sqlite3`, `request`, `redirect`, `url_for`, and
  `generate_password_hash`.
- `templates/register.html` — the changes listed above.
- `templates/login.html` — add `role="alert"` only.
- `static/css/style.css` — `.auth-error` hardcodes `border: 1px solid #f5c6c2`.
  Add a `--danger-border: #f5c6c2;` token to `:root`, next to `--danger-light`,
  and use `var(--danger-border)` instead. The page looks the same, but the
  hardcoded hex value is gone.
- `CLAUDE.md` — remove the register items from "Known gaps" (POST support
  and the hardcoded action). Keep the login items.

## Files to create
- `tests/conftest.py` — an `app`/`client` fixture that monkeypatches
  `database.db.DB_PATH` to a `tmp_path` file and calls `init_db()`, so tests
  never touch `expense_tracker.db`.
- `tests/test_registration.py` — tests for every slice and the definition of done.

## New dependencies
No new dependencies. Email checking uses the standard library `re` module. Do not add
`email-validator`, Flask-WTF, or similar packages.

## Rules for implementation
- No SQLAlchemy or ORMs. Use `get_db()` from `database/db.py`.
- Parameterised queries only. Never build SQL with f-strings or `%`.
- Passwords hashed with werkzeug `generate_password_hash`. Never store,
  log, or show the plaintext password or the confirm password.
- Use CSS variables — never hardcode hex values. Reuse the existing
  `.auth-*` and `.form-*` classes. Add no new CSS classes. The only CSS
  change is the `--danger-border` token.
- All templates extend `base.html`.
- **UI consistency:** `register.html` must look the same as `login.html`.
  It should differ only in its title, subtitle, fields, button label, and
  footer link. Don't add inline styles, new components, or per-field error
  markup. Use the single existing `auth-error` banner.
- **Reading input:** use `request.form.get(field, "")`, so a missing field
  becomes a validation error rather than a `400 Bad Request` from Flask.
- **Normalising input:** `name = " ".join(name.split())` trims the name and
  collapses repeated spaces. `email = email.strip().lower()`. Passwords are used
  exactly as typed.
- **Server-side validation** lives in `validate_registration(name, email,
  password, confirm_password)`. It returns the first error message, or `None`,
  and checks in this order:
  1. All four fields present → "All fields are required."
  2. Name is 2–100 characters → "Name must be between 2 and 100 characters."
  3. Email is ≤ 254 characters and matches `^[^@\s]+@[^@\s]+\.[^@\s]+$` →
     "Please enter a valid email address."
  4. Password is 8–128 characters → "Password must be between 8 and 128
     characters." The upper limit stops very long inputs from making
     hashing expensive.
  5. Password contains at least one letter and one digit →
     "Password must contain at least one letter and one number."
  6. Password equals confirm password → "Passwords do not match."

  These checks always run on the server. The HTML attributes are only hints,
  because the browser can be bypassed with `curl`.
- **Duplicate email:** detected by the `UNIQUE` constraint. Catch
  `sqlite3.IntegrityError` on insert. Do not do a separate SELECT first,
  which is racy. Show the error "An account with that email already exists."
- **On any error:** render `register.html` again with `error`, `name`, and
  `email` (the normalised values), and status 400. No row is inserted.
- Always close the connection, using `try/finally`, the same way `db.py` does.
- On success, `redirect(url_for('login'))`, which sends a 302.
- Out of scope for this step: CSRF tokens (no new dependency for them yet),
  rate limiting, email verification, and redirecting already logged-in
  users (Step 3).
- Build in vertical slices, following the order in the next section. Each
  slice goes all the way through: the route, then its logic, then template
  changes, then a test, then a manual check in the running app. The slice must
  work end to end before the next one starts. Do not build horizontally, for
  example by writing every route first and then every controller, or by
  leaving all testing until the end.

## Implementation order (vertical slices)
Each slice ends at a **checkpoint**. Its tests must pass (`pytest`) and its
behaviour must be confirmed in the running app (`python app.py`) before you
move on. Earlier slices' tests must stay green. If a slice breaks one,
fix it before continuing.

### Slice 0 — Test harness
- Create `tests/conftest.py` with the temporary-DB `app`/`client` fixture.
- Add one smoke test that `GET /register` returns 200.
- **Checkpoint:** `pytest` passes, and `expense_tracker.db` isn't modified by the test run.

### Slice 1 — `POST /register` happy path
- **Route:** add `methods=["GET", "POST"]` to `register()`.
- **Logic:** read the fields with `request.form.get` and normalise them.
  Insert the user with `generate_password_hash` using a parameterised
  query, then redirect to `url_for('login')`.
- **Template:** change the form's action to `url_for('register')`. Add the
  Confirm password field using the existing `form-group` markup.
- **Test:** a valid POST returns 302 to `/login`, and the row exists with a
  lowercased email, a normalised name, and a hashed password.
- **Checkpoint:** register in the browser, land on `/login`, and see the row
  in `sqlite3`. Compare `/register` and `/login` side by side: the card,
  inputs, button, and footer link look the same.

### Slice 2 — Input validation
- **Logic:** add `validate_registration` with the six ordered checks. When
  one fails, render the template again with `error`, `name`, and `email`,
  and status 400.
- **Template:** add the `value` attributes, the `minlength` / `maxlength` /
  `autocomplete` attributes, and `role="alert"` on `auth-error`. Add the
  same `role="alert"` to `login.html`.
- **Test:** one test per rule (missing field, short or long name, bad email,
  short or long password, no digit or no letter, mismatched confirm). Each
  returns 400, shows its exact message, and inserts no row. Name and email
  stay filled in, and both password fields are empty.
- **Checkpoint:** a `curl` POST that breaks each rule shows the matching
  error, which proves the server checks it and not only the browser.

### Slice 3 — Duplicate email
- **Logic:** catch `sqlite3.IntegrityError` on insert and show the
  duplicate-email error with status 400.
- **Test:** a second registration with the same email, in different case or
  with spaces, is rejected, and so is `demo@spendly.com`. The row count
  doesn't change.
- **Checkpoint:** registering the seed email in the browser shows the error
  in the same red banner style as login.

### Slice 4 — CSS token and wrap-up
- Add the `--danger-border` token, and use it in `.auth-error`.
- Update the "Known gaps" section of `CLAUDE.md`.
- **Checkpoint:** the "Auth pages" section of `static/css/style.css` has
  no hex values left. Hex values in the landing-page styles are pre-existing
  and out of scope. The error banner looks unchanged. Every item in the
  definition of done is checked, and the full `pytest` run is green.

## Definition of done
- [ ] `python app.py`, then `GET /register` shows the form, and the form's
      action resolves to `/register`.
- [ ] `/register` and `/login` look the same (layout, card, inputs, button,
      error banner, footer link). The only differences are the text and the fields.
- [ ] The form has Full name, Email address, Password, and Confirm password fields.
- [ ] Submitting a valid new name, email, and matching passwords (8+ characters,
      with a letter and a digit) redirects to `/login`.
- [ ] `sqlite3 expense_tracker.db "SELECT name,email,password_hash FROM users"`
      shows the new user. The email is lowercased, and `password_hash` starts
      with a werkzeug scheme prefix (for example `scrypt:`), not the plaintext.
- [ ] Registering again with the same email, including different letter case
      or extra spaces, shows "An account with that email already exists." and
      creates no second row.
- [ ] Registering with `demo@spendly.com` (the seed user) shows the same error.
- [ ] Each validation rule shows its exact message with status 400 when
      tested through `curl`, with no browser validation: missing field, name
      under 2 or over 100 characters, invalid email, password under 8 or over
      128 characters, password without a letter or without a digit, and
      passwords that don't match.
- [ ] After any error, the name and email fields are still filled in and both
      password fields are empty.
- [ ] The error banner has `role="alert"` on both `/register` and `/login`.
- [ ] The "Auth pages" section of `static/css/style.css` contains no hex
      colours. It uses only `var(--…)` tokens.
- [ ] Other routes are unchanged: `/login`, `/`, `/terms`, and `/privacy` still render.
- [ ] `pytest` passes, and the tests run against a temporary database file, not `expense_tracker.db`.
