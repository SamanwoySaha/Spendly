# Spec 06: Profile Date Filter

| Field | Value |
| --- | --- |
| Status | Draft |
| Size | Standard |
| Branch | `feature/profile-date-filter` |
| Created | 2026-12-25 |
| Stack | Python 3.10+, Flask 3.1, SQLite (`sqlite3`), Jinja2, plain CSS |

## 1. Overview

`/profile` shows totals and categories for all of a user's expenses. This feature lets a logged-in user limit the page to a date range, using preset links or custom From and To dates.

Spec 05 left date filtering for its own spec, and the landing page already advertises it: "last week, last month, or a custom period". The filter works through the query string of the existing route and needs no JavaScript.

## 2. Goals and non-goals

**Goals**

- One range applies to total spent, transaction count, top category, category breakdown and the transactions table, so the numbers agree.
- Four presets are offered: All time, Last 7 days, This month, Last month.
- Custom ranges can have a start, an end, or both.
- The range is in the URL, so reloading or bookmarking keeps it.
- `/profile` with no range behaves as it does today.

**Non-goals**

- Pagination or a "view all" page. The table still shows at most 10 rows.
- Filtering by category, amount or description.
- Remembering the range between visits, or through a login redirect. `login_required` redirects to `/login` without the query string, as it does today.
- Comparing periods, charts or exports.
- Adding, editing or deleting expenses (Steps 7 to 9).

## 3. Dependencies

- **Requires:** spec 05 (profile backend routes), which is in `main`.
- **Affects:** the `/profile` page, `get_category_totals` and `get_recent_expenses`. BR-1 of spec 05 ("There is no date filter") now holds only when no range is given.
- **Blockers:** None.

## 4. Current state

- `app.py` — `profile()` reads no input. It calls both expense queries, and `build_stats` derives the three stats from the category totals, so filtering that query also filters the stats.
- `database/db.py` — `get_category_totals(user_id)` and `get_recent_expenses(user_id, limit=10)` filter by user only. `profile()` is their only caller. `expenses.date` is `TEXT NOT NULL`, stored as `YYYY-MM-DD`, so text comparison gives date order.
- `templates/profile.html` — user card, stats, then two columns. The empty messages are `No expenses yet.` and `Nothing to show yet.`
- `static/css/style.css` — has `.form-group`, `.form-input`, `.btn-primary` and `.auth-error`.
- `static/css/profile.css` — page styles, with breakpoints at 900px and 600px.
- `tests/test_profile.py` — checks the unfiltered page through `GET /profile`.
- **Pattern to follow:** `validate_registration` in `app.py`, which returns the field and message for the first problem, and `templates/login.html` for linking an error to its fields.

## 5. User stories

### US-1: Use a preset range

As a logged-in user, I want to pick a common period with one click, so that I can see recent spending quickly.

Acceptance criteria:

- **Given** I have expenses in several months, **when** I select "Last month", **then** every figure and row covers only the previous calendar month, and "Last month" is marked as current.
- **Given** a range is active, **when** I select "All time", **then** I return to `/profile` with no filter.
- **Given** I have no expenses in the preset's period, **when** I select it, **then** I see the filtered empty state in section 13.

### US-2: Use a custom range

As a logged-in user, I want to enter my own dates, so that I can check any period.

Acceptance criteria:

- **Given** I enter From and To dates, **when** I select "Apply", **then** the page covers those dates, including both end dates, and the fields keep my values.
- **Given** I enter only one date, **when** I select "Apply", **then** the range is open on the other side.
- **Given** From is after To, **when** I select "Apply", **then** I see `From date must be on or before To date.` and the all-time figures.

## 6. User flows

**Main flow**

1. The user opens `/profile` and sees all-time figures.
2. The user selects a preset, or enters dates and selects "Apply".
3. The browser requests `/profile?start=YYYY-MM-DD&end=YYYY-MM-DD`.
4. The system validates the dates and renders the page for that range.

**Alternative and failure flows**

- At step 2, if both fields are blank, the system shows all time.
- At step 4, if a date is invalid or the order is wrong, the system returns 400 with an error message, the submitted values and all-time figures.
- At step 4, if the user is logged out, the system redirects to `/login`. After login they see `/profile` with no filter.

## 7. Functional requirements

| ID | Requirement | Priority | Story |
| --- | --- | --- | --- |
| FR-1 | The system must apply one date range to the stats, category breakdown and transactions table | Must | US-1, US-2 |
| FR-2 | The system must include expenses dated on the start date and on the end date | Must | US-2 |
| FR-3 | The system must accept a start only, an end only, both, or neither | Must | US-2 |
| FR-4 | The system must show all time when no range is given | Must | US-1 |
| FR-5 | The system must offer the four presets defined in BR-2 | Must | US-1 |
| FR-6 | The system must mark the preset that matches the applied range | Must | US-1 |
| FR-7 | The system must reject invalid input as described in section 12 | Must | US-2 |
| FR-8 | The system must state the applied range in words | Must | US-1, US-2 |
| FR-9 | The system must show at most 10 transactions, the newest in the range, while the totals cover the whole range | Must | US-1, US-2 |
| FR-10 | The system must show the filtered empty state when the range has no expenses | Must | US-1 |
| FR-11 | The system must keep the submitted dates in the form | Must | US-2 |

## 8. Business rules

- **BR-1:** An expense is in range when `start <= expenses.date <= end`. A missing bound is not checked.
- **BR-2:** Presets are calculated from the server's local date, `date.today()`, as `seed_db` does. The examples use 2026-12-25 as today.

| Preset | Start | End | Example |
| --- | --- | --- | --- |
| All time | None | None | No parameters |
| Last 7 days | Today minus 6 days | Today | 2026-12-19 to 2026-12-25 |
| This month | First day of this month | Last day of this month | 2026-12-01 to 2026-12-31 |
| Last month | First day of the previous month | Last day of the previous month | 2026-11-01 to 2026-11-30 |

- **BR-3:** Presets are ordinary links with explicit dates, not a separate parameter. A bookmarked preset therefore keeps its dates and does not move with the calendar.
- **BR-4:** A preset is current when both of its bounds equal the applied bounds, even if the user typed the dates. If none match, none is marked.
- **BR-5:** Future dates are allowed and future-dated expenses count, as in spec 05.
- **BR-6:** After an error, the applied range is all time, so "All time" is the current preset.
- **BR-7:** Ordering, ties, the 10-row limit and amount formatting stay as in spec 05 (BR-2 to BR-5).

## 9. Access control

| Action | Visitor | Logged-in user | Record owner | Admin |
| --- | --- | --- | --- | --- |
| Filter own expenses | No | Yes | Yes | No admin role exists |
| Filter another user's expenses | No | No | Not applicable | No admin role exists |

- **Enforced in:** `login_required` in `app.py`, and `WHERE user_id = ?` in both queries.
- **Visitor without access:** redirected to `/login`.
- **User without permission:** not possible, because the route takes no user ID. Unknown parameters such as `user_id` are ignored.

## 10. Routes and API

No new routes. `GET /profile` gains two optional parameters.

| Method | Path | Purpose | Access | Returns |
| --- | --- | --- | --- | --- |
| `GET` | `/profile` | Show the user's details and spending for a range | Logged in | HTML page |

### `GET /profile`

- **Input:** query parameters `start` and `end`, both optional, as `YYYY-MM-DD`. If one is repeated, the first value is used.
- **Success:** 200 with `profile.html`. `Cache-Control: no-store` is already set by `login_required`.
- **Errors:**

| Status | Cause | Response |
| --- | --- | --- |
| 302 | Not logged in | Redirect to `/login` |
| 400 | Invalid date, or start after end | `profile.html` with the error message and all-time figures |
| 500 | Database read fails | Flask's standard error page |

## 11. Database changes

No database changes. No index is added at the expected volume (section 16).

Two functions in `database/db.py` gain optional arguments. The defaults keep current behaviour.

| Function | Change |
| --- | --- |
| `get_category_totals(user_id, start=None, end=None)` | Counts only expenses in the range |
| `get_recent_expenses(user_id, limit=10, start=None, end=None)` | Returns only expenses in the range |

`start` and `end` are `YYYY-MM-DD` strings or `None`. Both queries can use the same fixed SQL condition, which skips a bound that is `None`:

```sql
AND date >= COALESCE(?, date)
AND date <= COALESCE(?, date)
```

## 12. Validation

Trim whitespace first. A blank value means "no bound". Check in this order and report only the first problem.

| Field | Required | Rules | Error message |
| --- | --- | --- | --- |
| `start` | No | A real date in exactly `YYYY-MM-DD` form | "Enter a valid From date." |
| `end` | No | A real date in exactly `YYYY-MM-DD` form | "Enter a valid To date." |
| `start` and `end` | — | `start` is on or before `end` | "From date must be on or before To date." |

`date.fromisoformat` alone is too lenient: from Python 3.11 it also accepts `20261225` and `2026-W52-5`. Also check that the parsed date's `isoformat()` equals the trimmed input.

An order error marks both fields as invalid. The server always validates; the browser's date picker is only a convenience.

## 13. User interface

**Pages, templates and components**

- **Create:** none.
- **Modify:** `templates/profile.html` — add a filter card between the user card and the stats, and the filtered empty messages.
- **Modify:** `static/css/profile.css` — add styles for the filter card.

**Filter card, in order**

1. Heading (`h2`, `.profile-heading`): `Filter by date`
2. Preset links in a list: `All time`, `Last 7 days`, `This month`, `Last month`
3. Error message, if any, with `role="alert"` and the `.auth-error` class
4. A `GET` form to `url_for('profile')` with two `type="date"` inputs, labelled `From` (`name="start"`) and `To` (`name="end"`), and a `.btn-primary` button, `Apply`
5. The applied range in words:

| Applied range | Text |
| --- | --- |
| All time | `Showing all time` |
| Both dates | `Showing 01 Dec 2026 to 25 Dec 2026` |
| Start only | `Showing from 01 Dec 2026` |
| End only | `Showing up to 25 Dec 2026` |

The form needs no CSRF token, because it only reads. Do not add `data-single-submit`.

**Screen states**

| Screen | Loading | Empty | Error | Success |
| --- | --- | --- | --- | --- |
| Profile, no range | Not applicable — server-rendered | Unchanged from spec 05 | Not applicable | All-time figures |
| Profile, with range | Not applicable — server-rendered | See below | Message in the card, all-time figures | Figures for the range |

**Empty text when a range is applied**

- Top category: `None`
- Instead of the table, and instead of the category list: `No expenses in this period.`

With no range, the existing texts (`None yet`, `No expenses yet.`, `Nothing to show yet.`) stay the same.

- **Entry point:** the filter card on `/profile`.
- **Small screens:** presets wrap onto new lines. At 600px and below, the two fields and the button stack at full width.

**Accessibility**

- Each input has a visible `<label>`. Invalid inputs have `aria-invalid="true"`, and `aria-describedby` points to the error.
- The current preset has `aria-current="true"` and differs by more than colour, for example with a border and heavier text.
- Links, inputs and the button have a visible `:focus-visible` outline. `.form-input` removes the default outline, so add one for this card in `profile.css`.

## 14. Errors and edge cases

| ID | Situation | Expected behaviour |
| --- | --- | --- |
| EC-1 | `?start=&end=` | All time, 200 |
| EC-2 | Start equals end | Expenses from that one day |
| EC-3 | `2026-02-30`, `20261225`, `25/12/2026` or `abc` | 400 with the message for that field |
| EC-4 | Both dates invalid | 400 with the From message only |
| EC-5 | Today is in January | "Last month" is December of the previous year |
| EC-6 | Last month was February | It ends on the 28th, or the 29th in a leap year |
| EC-7 | More than 10 expenses in range | 10 newest rows; totals include all |
| EC-8 | User has no expenses and applies a range | Filtered empty state |
| EC-9 | HTML in a parameter | Escaped by Jinja; 400 |
| EC-10 | Invalid text sent back to a date input | The value stays in the HTML, but the browser shows the field blank; the message names the field |
| EC-11 | Session expired | Redirect to `/login`; the range is lost |

## 15. Security and privacy

- **Main risks:** SQL injection or reflected HTML through the new parameters, and a filter that drops the user check.
- **Ownership checks:** both queries keep `user_id = ?` with `g.user["id"]`.
- **Injection and output:** fixed SQL with `?` placeholders; never build the condition with string formatting. Autoescaping stays on; no `|safe`.
- **Request forgery:** not applicable — the route only reads.
- **Rate limits:** not applicable — a login-protected read of the user's own data.
- **Personal data:** nothing new is stored. The URL holds only dates.
- **Never log:** expense amounts, descriptions or email addresses.

## 16. Performance

- **Expected volume:** up to 5,000 expenses per user, as in spec 05.
- **Pagination:** none; the table is capped at 10 rows.
- **Queries to watch:** still two expense queries per page view. Filter in SQL, not in Python.
- **Caching:** none.

## 17. Outside services and background work

Not applicable — none are used.

## 18. Configuration and packages

- **Environment variables:** none new.
- **New packages:** No new dependencies.

## 19. Logging and monitoring

- **Log:** nothing new.
- **Watch after release:** 500 responses on `/profile`.

## 20. Files

**Change**

| File | Change |
| --- | --- |
| `database/db.py` | Add the optional range to both expense queries and update their docstrings |
| `app.py` | Read and validate `start` and `end` in `profile()`; add small helpers for parsing, presets and the range text |
| `templates/profile.html` | Filter card and filtered empty messages |
| `static/css/profile.css` | Filter card styles |
| `CLAUDE.md` | Mention the optional date range in the `GET /profile` row |

**Create**

| File | Purpose |
| --- | --- |
| `tests/test_profile_filter.py` | Tests for this feature |

## 21. Rules for implementation

- SQL lives only in `database/db.py`, with `?` placeholders. No ORM.
- Pass dates to SQLite as `isoformat()` strings. The default `date` adapter is deprecated from Python 3.12.
- Keep `profile()` to fetching data and rendering. Put parsing, presets and text in helpers.
- The preset helper takes today's date as an argument, so tests can use fixed dates.
- Build every link with `url_for('profile', start=..., end=...)`. It leaves out parameters that are `None`.
- Keep the existing template context names and shapes from spec 05. Add the filter as one new `date_filter` value.
- Use the existing design tokens. No hex colours or inline styles in `profile.html` or `profile.css`.
- Keep the existing markup that tests read: add no `<dd>`, and keep the filter card above the stats.
- No JavaScript is needed.
- Do not change behaviour outside this spec, and do not implement the stub routes.

## 22. Implementation order

1. Add the range arguments to the two queries — check: existing tests pass.
2. Add the parsing, preset and range-text helpers — check: the BR-2 examples match.
3. Connect them to `profile()` — check: `/profile?start=2026-12-01&end=2026-12-25` changes the totals.
4. Add the filter card, empty messages and styles — check: presets, form and errors work in the browser at desktop width and at 600px.
5. Add the tests and update `CLAUDE.md` — check: `pytest` passes.

## 23. Test plan

| ID | Type | Scenario | Expected result | Covers |
| --- | --- | --- | --- | --- |
| T-1 | Integration | Expenses the day before, on and after each bound; both dates given | Stats, categories and rows include the bounds and nothing outside | FR-1, FR-2 |
| T-2 | Integration | Start only, end only, blank values, no parameters | Open-ended or all-time results with the matching range text | FR-3, FR-4, FR-8 |
| T-3 | Unit | Presets for 2026-12-25, 2027-01-15, 2027-03-10 and 2028-03-10 | Dates as in BR-2, EC-5 and EC-6 | FR-5 |
| T-4 | Integration | Follow each preset link; then a custom range matching none | Only the matching preset has `aria-current="true"`; none for the custom range | FR-5, FR-6 |
| T-5 | Integration | Each value in EC-3, for each field; both invalid; start after end | 400, exact message, `aria-invalid` on the right fields, all-time figures | FR-7 |
| T-6 | Integration | 12 expenses in range and 1 newer one outside | 10 newest in range; count is 12 | FR-9 |
| T-7 | Integration | Range with no expenses | `₹0.00`, `0`, `None` and `No expenses in this period.` twice | FR-10 |
| T-8 | Integration | Valid range, and an HTML value in `start` | Values kept in the inputs; HTML escaped | FR-11 |
| T-9 | Integration | Two users with expenses in the same range | Each sees only their own | FR-1 |
| T-10 | Integration | Visitor opens `/profile?start=2026-12-01` | Redirect to `/login` | FR-1 |
| T-11 | Manual | Keyboard use, and the layout at 600px | Focus is visible; fields stack; no sideways page scroll | FR-5 |

- **Test data:** use the `app` fixture in `tests/conftest.py` and the `client` fixture from `pytest-flask`. Insert expenses with fixed dates through `database.db.get_db()`. Test presets with a fixed date passed to the helper.
- **Regression:** `tests/test_profile.py` must pass without changes.
- **Command:** `pytest`

## 24. Release and rollback

- **Release:** deploy the code; there is no migration or configuration change.
- **Rollback:** revert the feature's commits. No data is affected.

## 25. Assumptions and open questions

**Assumptions**

- **A-1:** Presets and custom dates are both offered (confirmed).
- **A-2:** The range applies to every figure on the page (confirmed).
- **A-3:** The default is all time (confirmed).
- **A-4:** The table keeps its 10-row limit (confirmed).
- **A-5:** The landing page's "last week" is offered as "Last 7 days", including today, not the previous Monday to Sunday. If this is wrong, only the preset helper and its label change.
- **A-6:** "This month" runs to the end of the month, so it includes expenses dated later this month.
- **A-7:** The server's local date is good enough for presets. On a server set to UTC, users in India would get the previous day's presets between 00:00 and 05:30.
- **A-8:** Invalid input shows all-time figures with an error, instead of an empty page.
- **A-9:** `expenses.date` is always `YYYY-MM-DD`, as in spec 05. Step 7 must validate this.

**Open questions**

None.

## 26. Definition of done

- [ ] `/profile` with no parameters shows the same figures as before
- [ ] Each preset shows only its own period and is marked as current
- [ ] A custom range includes expenses on both end dates, in the stats, categories and table
- [ ] A From date after the To date returns 400 and shows `From date must be on or before To date.`
- [ ] `/profile?start=2026-02-30` returns 400 and shows `Enter a valid From date.`
- [ ] A range with no expenses shows `No expenses in this period.` in both sections
- [ ] With more than 10 expenses in range, the table has 10 rows and the count includes all of them
- [ ] A logged-out visit with a range redirects to `/login`
- [ ] One user's expenses never appear on another user's page
- [ ] All tests pass with `pytest`, with `tests/test_profile.py` unchanged
