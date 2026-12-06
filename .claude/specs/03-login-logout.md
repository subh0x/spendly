# Spec: Login and Logout

## Overview
Step 3 makes the existing "Sign in" form work and adds sessions. Today
`/login` only renders `login.html`, even though the form POSTs to it, and
`/logout` returns a stub string. This step checks the submitted email and
password against `users.password_hash` using werkzeug, keeps the user's id in
Flask's signed `session` cookie, and clears that cookie on logout. The navbar
then changes depending on whether someone is logged in. Logged-in users who
open `/login` or `/register` are sent away from those pages, which Step 2
put off until now. The profile page and the dashboard come in Step 4, so a
successful login redirects to the `/profile` placeholder.

## Depends on
- Step 1 (Database setup): `get_db()` and the `users` table in `database/db.py`.
- Step 2 (Registration): `/register` creates users with
  `generate_password_hash`, normalises emails to lowercase, and redirects to
  `/login`. `tests/conftest.py` provides the temporary-DB `app` fixture, and
  pytest-flask provides `client`.

## Routes
- `GET /login` — render the sign-in form. A user who is already logged in is
  redirected to `url_for('profile')` — public
- `POST /login` — check the credentials. On success, clear the session, set
  `session["user_id"]`, and redirect to `url_for('profile')`. On failure,
  render the form again with `error` and the entered `email`, and status 401
  — public
- `GET /logout` — clear the session and redirect to `url_for('landing')`. This
  replaces the existing placeholder. It works whether or not someone is logged in
  — public
- `GET /register` and `POST /register` (existing) — a user who is already
  logged in is redirected to `url_for('profile')`. Nothing else changes — public

The POST is added to the existing `login()` view with
`methods=["GET", "POST"]`. `/logout` replaces its stub in place. Do not
create second views.

## Database changes
No database changes. `users(id, email UNIQUE, password_hash)` already holds
everything that login needs. Sessions live in Flask's signed cookie, not in
the database.

## Templates
- **Create:** none.
- **Modify:** `templates/login.html`
  - Change `action="/login"` to `action="{{ url_for('login') }}"`.
  - Add `value="{{ email or '' }}"` to the email input, so the email stays
    filled in after a failed login. Never put the password back in the form.
  - Add `autocomplete="email"` to the email input and
    `autocomplete="current-password"` to the password input.
  - Keep the structure, classes, and `role="alert"` banner exactly as they are.
- **Modify:** `templates/base.html`, inside `.nav-links`:
  - If `session.user_id` is set, show one link, **Sign out**
    (`url_for('logout')`), with class `nav-cta`. It keeps that class so the
    existing mobile rule, which hides non-CTA links, still shows it.
  - Otherwise, keep the current **Sign in** and **Get started** links unchanged.

## Files to change
- `app.py`
  - Import `os`, `session`, and `check_password_hash`.
  - Load `.env` with `python-dotenv`, then set
    `app.secret_key = os.environ.get("SECRET_KEY")` right after
    `app = Flask(__name__)`. Raise a clear error if it is missing. There is no
    hardcoded fallback. `.env.example` documents the variable.
  - Add POST handling to `login()`, replace the `logout()` stub, and add the
    logged-in redirect to `login()` (GET) and `register()` (GET and POST).
- `templates/login.html` — the changes listed above.
- `templates/base.html` — the navbar change listed above.
- `CLAUDE.md`
  - Remove all three "Known gaps" items, because login POST, the hardcoded
    action, and session/`secret_key` are fixed here.
  - Update the Architecture bullet for `app.py`: `/login` handles GET/POST,
    `/logout` is implemented, and `/logout` is no longer listed as a placeholder.
  - Document the `SECRET_KEY` environment variable under Commands.

## Files to create
- `tests/test_auth.py` — tests for every slice below. Reuse the existing
  `conftest.py` fixtures and do not change them.

## New dependencies
One new dependency: `python-dotenv`, to load `SECRET_KEY` from `.env`.
Flask's built-in `session` and werkzeug's `check_password_hash` cover the rest. Do not add Flask-Login or Flask-WTF.

## Rules for implementation
- No SQLAlchemy or ORMs. Use `get_db()` and close it with `try/finally`.
- Parameterised queries only:
  `SELECT id, password_hash FROM users WHERE email = ?`.
- Passwords hashed with werkzeug. Verify them with `check_password_hash`.
  Never log, store, or show the plaintext password.
- Use CSS variables — never hardcode hex values. No CSS changes are expected.
  The navbar reuses `.nav-links` and `.nav-cta`.
- All templates extend `base.html`.
- **Reading input:** use `request.form.get(field, "")`. Normalise the email
  the same way registration does, with `email.strip().lower()`. Use the
  password exactly as typed.
- **One generic error:** an unknown email, a wrong password, and an empty
  field all show the same message, "Invalid email or password.", with status
  401. Never say which part was wrong, because that would let someone check
  which emails have accounts.
- **Session fixation:** call `session.clear()` before setting
  `session["user_id"] = user["id"]` on a successful login.
- **Store only `user_id` in the session.** No email, name, or hash.
- **Logout:** call `session.clear()`, then redirect to `url_for('landing')`.
  It uses GET to match the existing navbar link and placeholder. CSRF
  protection on logout is out of scope until a CSRF solution is added.
- **Already logged in:** at the top of `login()` and `register()`, if
  `session.get("user_id")` is set, `return redirect(url_for('profile'))`. Two
  call sites don't need a decorator. A `login_required` decorator belongs to
  Step 4, when the first protected route exists.
- Out of scope: protecting `/profile` (Step 4), "remember me", password
  reset, rate limiting or lockout, CSRF tokens, and flash messages.
- Build in vertical slices, in the order given in "Implementation order".
  Each slice goes all the way through: route, then logic, then template, then
  a test, then a check in the running app. It must work end to end before
  the next slice starts. Never build horizontally, for example by writing every
  route first and then every controller, or by leaving all testing until the end.

## Implementation order (vertical slices)
The existing `conftest.py` (temporary DB plus the seeded demo user) and the
pytest-flask `client` fixture are enough, so this step needs no Slice 0. In
tests, create a fresh user by POSTing to `/register`, or use the seed user
`demo@spendly.com` / `demo123`. Every slice must leave `test_registration.py`
green.

### Slice 1 — `POST /login` happy path and session
- **Route:** add `methods=["GET", "POST"]` to `login()`.
- **Logic:** set `app.secret_key`. Normalise the email, `SELECT` the user,
  and check the password with `check_password_hash`. On success, clear the
  session, set `user_id`, and redirect to `url_for('profile')`.
- **Template:** change the form action in `login.html` to `url_for('login')`
  and add the `autocomplete` attributes.
- **Test:** POSTing valid credentials (the seed user, and a freshly
  registered user with a mixed-case email that has spaces around it) returns
  302 to `/profile`. Afterwards, `session["user_id"]` matches that user's id.
  Check it with `client.session_transaction()`.
- **Checkpoint:** sign in as `demo@spendly.com` / `demo123` in the browser,
  land on the `/profile` placeholder, and see a `session` cookie in devtools.

### Slice 2 — Invalid credentials
- **Logic:** if the user is not found, the password is wrong, or a field is
  empty, render `login.html` with `error="Invalid email or password."` and
  the normalised `email`, and status 401. Don't set a session.
- **Template:** add `value="{{ email or '' }}"` to the email input.
- **Test:** a wrong password, an unknown email, and a missing email or
  password each return 401, show the exact message, set no `user_id`, keep
  the email filled in, and leave the password input empty.
- **Checkpoint:** a wrong password sent with `curl -X POST` shows the error
  banner with status 401. In the browser, the email field stays filled in.

### Slice 3 — Logout
- **Route:** replace the `/logout` stub.
- **Logic:** call `session.clear()` and redirect to `url_for('landing')`.
- **Test:** after logging in, `GET /logout` returns 302 to `/` and
  `user_id` is gone from the session. Logging out while not logged in also
  returns 302 without an error.
- **Checkpoint:** after signing in, opening `/logout` lands on the home page,
  and the `session` cookie is cleared or emptied.

### Slice 4 — Session-aware navbar
- **Template:** add the `{% if session.user_id %}` branch to `base.html`.
- **Test:** when logged out, `/` contains "Sign in" and "Get started" and
  doesn't contain "Sign out". When logged in, it contains "Sign out" linking
  to `/logout`, and doesn't contain "Get started".
- **Checkpoint:** the navbar changes on login and logout, including at phone
  width, where Sign out stays visible.

### Slice 5 — Redirect logged-in users away from auth pages
- **Logic:** add the `session.get("user_id")` check to the top of `login()`
  and `register()`.
- **Test:** when logged in, `GET /login`, `GET /register`, and `POST /register`
  each return 302 to `/profile`, and the POST creates no new row. When logged
  out, both pages still return 200.
- **Checkpoint:** while signed in, typing `/login` or `/register` in the
  address bar redirects to `/profile`.

### Slice 6 — Wrap-up
- Update `CLAUDE.md` (Known gaps, the `app.py` architecture bullet, and
  `SECRET_KEY` under Commands).
- **Checkpoint:** every item in the definition of done is checked, and the
  full `pytest` run is green.

## Definition of done
- [ ] `GET /login` renders the form, and its action resolves to `/login`
      through `url_for`.
- [ ] Signing in as `demo@spendly.com` / `demo123` redirects to `/profile`,
      and a session cookie is set.
- [ ] A user registered through `/register` can sign in with their email
      in any letter case or with spaces around it.
- [ ] A wrong password, an unknown email, or an empty field shows "Invalid
      email or password." with status 401 (check it with `curl`), and the email
      field stays filled in while the password field is empty.
- [ ] A failed login sets no session (the navbar still shows "Sign in").
- [ ] When logged in, the navbar shows only "Sign out", which is still visible
      at phone width. When logged out, it shows "Sign in" and "Get started".
- [ ] `/logout` clears the session and redirects to `/`. Opening it while
      logged out doesn't raise an error.
- [ ] When logged in, opening `/login` or `/register` redirects to `/profile`.
- [ ] The session stores only `user_id`.
- [ ] `app.secret_key` reads `SECRET_KEY` from `.env` (or the environment),
      the app refuses to start without it, and `.env.example` and `CLAUDE.md`
      document it.
- [ ] Other routes are unchanged: `/`, `/terms`, and `/privacy` render, and
      registration still works when logged out.
- [ ] `pytest` passes (`test_registration.py` and `test_auth.py`) against
      the temporary database.
