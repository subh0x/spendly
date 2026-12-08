# Spec: Date Filter for Profile Page

## Overview
Step 6 lets a logged-in user narrow the profile page to a date range. Today
`/profile` always shows all-time numbers: the summary stats, the transaction
history, and the category breakdown each cover every expense the user has.
This step adds an optional `from` / `to` date range, sent as GET query
parameters (`/profile?from=2026-12-01&to=2026-12-31`), so the page answers
"what did I spend this month?" The three expense sections all use the same
range, so the numbers on the page always agree with each other. The user card
does not change. Quick presets ("This month", "Last 30 days", "All time")
cover the common cases, and a small form handles custom ranges. Because the
filter lives in the URL, a filtered view can be bookmarked and reloaded, and
the browser's back button works. No new tables or routes are needed. The
filter is a `WHERE date BETWEEN` added inside the existing query helpers.

## Depends on
- Step 1: Database setup (`expenses.date` is stored as ISO `YYYY-MM-DD` text)
- Step 3: Login / Logout (`session["user_id"]`, the `login_required` decorator)
- Step 4: Profile page UI (`templates/profile.html` and the `.profile-*` styles)
- Step 5: Profile backend (`database/queries.py` helpers that the filter extends)

## Routes
No new routes. The existing route changes:
- `GET /profile` — now accepts the optional query parameters `from` and `to`
  (ISO dates, both inclusive, each optional) — logged-in

Behaviour of the parameters:
| Input | Result |
|---|---|
| neither given, or both empty | all-time view (same as today) |
| only `from` | expenses on or after `from` |
| only `to` | expenses on or before `to` |
| both, `from` <= `to` | expenses in `[from, to]` |
| a value that isn't a valid date | status 400, error "Please enter valid dates.", page shows the all-time view |
| `from` > `to` | status 400, error "Start date must be on or before end date.", page shows the all-time view |

## Database changes
No database changes. `expenses.date` is `TEXT NOT NULL` holding ISO dates
(checked against `database/db.py`), so comparing the strings sorts them
correctly. A plain `date >= ? AND date <= ?` is enough.

## Templates
- **Create:** none
- **Modify:** `templates/profile.html`
  - Add a filter bar between the header and the user card:
    - Preset links: "This month", "Last 30 days", "All time". Each is a
      `url_for('profile', ...)` link. The preset that matches the current
      range gets `aria-current="true"` and an active style.
    - A `<form method="get" action="{{ url_for('profile') }}">` with two
      labelled `<input type="date">` fields (`name="from"`, `name="to"`),
      pre-filled with the current range, plus an "Apply" button.
    - An inline error message (`role="alert"`) when the route passes `error`.
  - Subtitle: when a range is active, show it with `date_short`, for example
    "Showing 01 Dec 2026 – 31 Dec 2026". An open-ended range shows "From …"
    or "Up to …". Keep the current subtitle for the all-time view.
  - Empty states: when a range is active and has no expenses, show
    "No expenses in this period." instead of "No expenses yet."
    (do the same for the category breakdown).

## Files to change
- `database/queries.py` — add the optional `start_date=None, end_date=None`
  keyword arguments to `get_summary_stats`, `get_recent_transactions`, and
  `get_category_breakdown`, built by one private helper
  (`_date_clause(start_date, end_date)`) that returns the SQL fragment and
  its parameters. `get_user_by_id` doesn't change.
- `app.py` — add `parse_date_range(args)` (returns `(start, end, error)`),
  pass the range to the three helpers in `profile()`, build the presets, and
  return 400 when `error` is set
- `templates/profile.html` — filter bar, range subtitle, filtered empty states
- `static/css/style.css` — `.profile-filter*` styles built from the existing tokens
- `tests/test_profile.py` — route tests for the filter
- `tests/test_backend_connection.py` — helper tests for the date arguments
- `CLAUDE.md` — document the `from`/`to` parameters and the new helper arguments

## Files to create
None.

## New dependencies
No new dependencies. Dates are parsed with `datetime.date.fromisoformat`.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only. Dates are bound as `?` parameters and never
  formatted into the SQL. Only the fixed fragment from `_date_clause` is
  concatenated.
- Passwords hashed with werkzeug (auth doesn't change in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No inline styles (the existing `test_profile_template_has_no_inline_styles_or_hex` must stay green)
- `database/queries.py` stays free of Flask imports. The helpers take
  `datetime.date` objects or `None`, and the route does all parsing and
  validation of request input.
- Normalise parsed dates with `.isoformat()` before binding them. Python
  3.11+ `fromisoformat` also accepts forms like `20261201`, and the SQL
  comparison needs the canonical `YYYY-MM-DD` form.
- Every expense query still filters by `user_id`, so the range never widens
  what one user can see
- Calling the helpers without the new arguments must behave exactly as
  before, so the existing Step 5 tests pass unchanged
- Preset dates are computed from `date.today()` inside the route. "This
  month" runs from the 1st to the last day of the current month. "Last 30
  days" runs from `today - 29 days` to `today`. "All time" has no parameters.
- Build in vertical slices, in the order given in "Implementation order".
  Each slice goes all the way through: route, then logic, then template, then
  a test, then a check in the running app. It must work end to end before
  the next slice starts. Never build horizontally, for example by writing every
  route first and then every controller, or by leaving all testing until the end.

## Implementation order (vertical slices)

The test harness already has what this feature needs: `app`/`client`
fixtures with a temporary seeded DB, and a `login()` helper in
`tests/test_profile.py`. No Slice 0 is needed. The seed expenses all fall in
the current month on days 2, 4, 6, 9, 12, 15, 18, and 22, so tests must build
their ranges from `date.today().replace(day=N)` rather than hardcoding dates.

### Slice 1 — Filter by a full range (happy path)
- **Route:** `GET /profile` reads `from` and `to`
- **Logic:** `_date_clause` in `queries.py`, plus the new keyword arguments on
  the three helpers. `parse_date_range` in `app.py` handles valid input only
  for now. `profile()` passes `start_date` / `end_date` to all three helpers.
- **Template:** a minimal form with the two date inputs and "Apply", pre-filled
  from the range. A range subtitle.
- **Test:**
  - helpers: in the range day 1 to day 10, `get_summary_stats` gives total 2120.0,
    count 4, top "Bills". `get_recent_transactions` returns those 4, newest
    first. `get_category_breakdown` returns 4 categories whose `pct` values sum to 100.
  - helpers: both bounds are inclusive (a range of exactly day 6 to day 6 gives
    one ₹1,200 Bills expense).
  - helpers: called with no date arguments, the results equal the Step 5 values.
  - route: `/profile?from=<day1>&to=<day10>` returns 200 and shows "₹2,120.00".
    It doesn't show "New shoes" (day 15), and the inputs carry the submitted values.
  - route: a second user's expenses inside the range don't appear (isolation).
- **Checkpoint:** log in as demo@spendly.com, pick 1st to 10th of this month in
  the form, and check the total reads ₹2,120.00 with 4 rows. Clear the URL
  parameters and check the total is back to ₹4,999.00.

### Slice 2 — Open-ended ranges
- **Route:** `GET /profile?from=…` and `GET /profile?to=…`
- **Logic:** `_date_clause` adds only the bounds that are present. Empty
  strings count as missing.
- **Template:** subtitle shows "From …" or "Up to …"
- **Test:** `from=<day16>` only gives total ₹480.00 (days 18 and 22). `to=<day5>` only
  gives ₹570.00 (days 2 and 4). `from=&to=` gives the all-time ₹4,999.00.
- **Checkpoint:** `curl -b` with a logged-in cookie, or the browser, with only
  one field filled. The totals match the test values.

### Slice 3 — Validation errors
- **Route:** `GET /profile` with bad input
- **Logic:** `parse_date_range` returns an error for a date that doesn't parse
  and for `from > to`. `profile()` then ignores the range, shows the all-time
  data, and responds 400.
- **Template:** an error message with `role="alert"`, reusing the look of
  `.auth-error` (or a `.profile-filter-error` built from the same tokens)
- **Test:** `from=not-a-date` gives 400, "Please enter valid dates.", and ₹4,999.00.
  `from=2026-13-01` gives 400. `from=<day10>&to=<day1>` gives 400 and "Start date must be on
  or before end date."
- **Checkpoint:** edit the URL by hand to a bad date and to a reversed range.
  The page renders with the message and doesn't crash (no 500).

### Slice 4 — Filtered empty states
- **Route:** `GET /profile` with a range that has no expenses
- **Logic:** pass `filtered` (True when a range is active) to the template
- **Template:** "No expenses in this period." and its category-breakdown
  equivalent when `filtered` is set. Stats show ₹0.00, 0, and "—".
- **Test:** a range in a past year shows "No expenses in this period.", "₹0.00",
  and doesn't show "No expenses yet.". A new user with no range still sees
  "No expenses yet."
- **Checkpoint:** in the browser, pick a range in last year. Both cards show
  the period message and the stats read zero.

### Slice 5 — Presets
- **Route:** no change. The presets are links back to `GET /profile`.
- **Logic:** the route builds `presets` as a list of `(label, from, to, active)`
  for "This month", "Last 30 days", and "All time", computed from `date.today()`.
  `active` is True when the current range equals that preset.
- **Template:** a row of preset links above the form, with
  `aria-current="true"` and an active class on the matching one. Styling goes
  in `.profile-filter*` in `style.css`, built from the tokens and wrapping on
  narrow screens.
- **Test:** the page contains a link whose `from` is the 1st of this month and
  whose `to` is its last day. Requesting that URL marks "This month" active.
  With no parameters, "All time" is active. The "Last 30 days" link has
  `from = today - 29` and `to = today`.
- **Checkpoint:** click each preset in the browser and watch the URL, the
  subtitle, the stats, and the active highlight update. Check the layout at
  phone width.

### Slice 6 — Wrap-up
- Update `CLAUDE.md`: the `/profile` `from`/`to` parameters and the 400 on
  invalid input, plus the `start_date` / `end_date` arguments on the
  `queries.py` helpers
- Run the full `pytest` suite. Everything is green, including the unchanged
  Step 4 and Step 5 tests.
- Go through every item in the Definition of done in the running app

## Definition of done
- [ ] `/profile` with no query parameters looks and totals exactly as before (₹4,999.00, 8 transactions, top "Shopping" for the demo user)
- [ ] Choosing the 1st to 10th of the current month and pressing Apply shows ₹2,120.00, 4 transactions, and top category "Bills", and the URL contains `from=` and `to=`
- [ ] The transaction table and the category breakdown show only expenses inside the chosen range, and the breakdown percentages add up to 100
- [ ] Both range bounds are inclusive
- [ ] Filling only "from" or only "to" filters on that one bound
- [ ] Reloading or bookmarking a filtered URL shows the same filtered view, and the date inputs keep their values
- [ ] An invalid date or a reversed range shows a clear error message with status 400, never a 500
- [ ] A range with no expenses shows "No expenses in this period." and ₹0.00
- [ ] "This month", "Last 30 days", and "All time" presets work, and the active one is highlighted
- [ ] Another user's expenses never appear, whatever the range
- [ ] No hardcoded hex colours or inline styles were added, and the filter bar wraps cleanly at phone width
- [ ] `pytest` passes in full
