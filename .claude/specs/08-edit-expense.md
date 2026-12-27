# Spec 08: Edit Expense

| Field | Value |
| --- | --- |
| Status | Draft |
| Size | Standard |
| Branch | `feature/edit-expense` |
| Created | 2026-12-27 |
| Stack | Python 3.10+, Flask 3.1, SQLite (`sqlite3`), Jinja2, plain CSS |

## 1. Overview

This feature lets a logged-in user correct an expense they have already saved. Each row of the "Recent transactions" table on `/profile` gets an "Edit" link. It opens a form filled with the expense's current values. Saving updates the expense and returns the user to the profile page, with the same date filter they came from and a confirmation message.

Since spec 07, users can add expenses but cannot fix a wrong amount, category, date or description. This replaces the stub at `/expenses/<id>/edit` (Step 8). It is also the first route that takes a record ID, so it sets the pattern for keeping one user out of another user's records, which Step 9 can follow.

## 2. Goals and non-goals

**Goals**

- A user can change the amount, category, date and description of any of their own expenses listed on `/profile`.
- An edited expense passes exactly the same checks as a new one.
- A user cannot read or change another user's expense, or find out whether it exists.
- The user returns to the date range they were looking at.

**Non-goals**

- Deleting expenses (Step 9). That stub stays as it is.
- A page listing every expense. `/profile` shows the 10 newest expenses in the chosen range, so older ones are reached with the date filter.
- Edit history, undo, or a "last edited" time.
- Warning about edits made in two tabs. The last save wins.
- Editing several expenses at once, or inside the table.
- Returning to the form after login. Login leads to `/profile`, as today.

## 3. Dependencies

- **Requires:** specs 01 (tables), 03 (login, CSRF, `login_required`), 05 and 06 (profile data and date filter) and 07 (form, validator, flash messages). All are in `main`.
- **Affects:** `/profile`, whose table gains a column; `/expenses/add`, whose template and view are partly shared with the new page but must behave as before.
- **Blockers:** None.

## 4. Current state

- `app.py` — `edit_expense(id)` is a GET-only stub in the "Placeholder routes" section. It returns a raw string and has no `login_required`.
- `app.py` — `add_expense()` reads the form, calls `validate_expense(amount, category, expense_date, description, today)` and renders the form again with a 400 on error. It builds `form_options` (`categories`, `min_date`, `max_date`) inline.
- `app.py` — `validate_date_range(start, end)` returns `((), None)` for a valid range. `profile()` passes `date_filter` to the template, with `applied_start` and `applied_end` as `YYYY-MM-DD` or `None`.
- `app.py` — nothing uses `abort(404)` yet, and there is no custom error page. The only `abort()` is the CSRF 400.
- `database/db.py` — no function reads or updates a single expense. `get_recent_expenses()` selects `date, description, category, amount`, without `id`.
- `templates/add_expense.html` — the form page. `templates/profile.html` — the table, with four columns.
- `templates/base.html` — already shows flash messages.
- `static/css/add_expense.css` — field height and focus outline. Both suit the edit page unchanged.
- `static/css/profile.css` — table styles. There is no style for a link in the table, and the global `a` rule in `static/css/style.css` makes a plain link look like text.
- `tests/test_profile.py` — `rows_of()` returns the text of every `<td>` in a row. It is also imported by `tests/test_add_expense.py` and `tests/test_profile_filter.py`, where tests compare whole rows.
- **Pattern to follow:** `add_expense()` in `app.py` with `templates/add_expense.html`.

## 5. User stories

### US-1: Fix an expense

As a logged-in user, I want to change an expense I saved, so that my totals are right.

Acceptance criteria:

- **Given** I have an expense on `/profile`, **when** I select its "Edit" link, **then** I see a form holding its current amount, category, date and description.
- **Given** the form is open, **when** I change the amount and save, **then** I land on `/profile`, see `Expense updated.`, and the table and totals show the new amount.
- **Given** I enter an amount of `0`, **when** I save, **then** I see `Amount must be between ₹0.01 and ₹99,99,999.99.`, my entries are kept, and the expense is unchanged.

### US-2: Keep my place

As a logged-in user, I want to return to the period I was looking at, so that I can fix several older expenses in a row.

Acceptance criteria:

- **Given** `/profile` is filtered to 1–31 March 2025, **when** I edit an expense from it and save, **then** I return to `/profile?start=2025-03-01&end=2025-03-31`.
- **Given** the same filter, **when** I select "Back to profile" instead, **then** I return to the same address and nothing is saved.
- **Given** the edit address has an invalid `start` or `end`, **when** I save, **then** I return to `/profile` without a filter.

### US-3: Keep my expenses private

As a user, I want nobody else to be able to open or change my expenses.

Acceptance criteria:

- **Given** an expense belongs to someone else, **when** I open or submit its edit address, **then** I get the same 404 page as for an expense that does not exist, and it is unchanged.
- **Given** I am logged out, **when** I open any edit address, **then** I am redirected to `/login`.

## 6. User flows

**Main flow**

1. The user selects "Edit" in a row on `/profile`.
2. The system finds the expense, checks that the user owns it, and shows the form filled in.
3. The user changes one or more fields and selects "Save changes".
4. The system validates the input, updates the expense and redirects to `/profile` with the same date range.
5. The profile page shows `Expense updated.` once.

**Alternative and failure flows**

- At step 2, if the expense is missing or belongs to someone else, the system returns 404.
- At step 3, if the user selects "Back to profile", nothing is saved.
- At step 4, if a value is invalid, the system returns 400 and shows the form with the message and the submitted values.
- At step 4, if the expense no longer exists, the system returns 404.
- At step 4, if the CSRF token is missing or wrong, the existing check returns 400 with "Your form expired. Go back, reload the page and try again."

## 7. Functional requirements

| ID | Requirement | Priority | Story |
| --- | --- | --- | --- |
| FR-1 | Each row of the transactions table must have an "Edit" link to that expense's form | Must | US-1 |
| FR-2 | The form must open with the expense's stored values | Must | US-1 |
| FR-3 | A valid submission must update the amount, category, date and description of that expense, and nothing else in the database | Must | US-1 |
| FR-4 | After saving, the system must redirect to `/profile` and show `Expense updated.` exactly once | Must | US-1 |
| FR-5 | The system must apply every check in section 12, and change nothing if any check fails | Must | US-1 |
| FR-6 | After an error, the form must hold the submitted values, not the stored ones | Must | US-1 |
| FR-7 | A blank description must be stored as `NULL` | Must | US-1 |
| FR-8 | The date range applied on `/profile` must be kept through the link, the form, an error, "Back to profile" and the redirect | Must | US-2 |
| FR-9 | An invalid date range in the edit address must be ignored | Must | US-2 |
| FR-10 | Another user's expense and a missing expense must give the same 404 response, for GET and POST | Must | US-3 |
| FR-11 | Visitors must not reach the form or change an expense | Must | US-3 |
| FR-12 | The system must reject a POST without a valid CSRF token | Must | US-3 |
| FR-13 | `/expenses/add` must behave as it did before | Must | US-1 |

## 8. Business rules

- **BR-1:** Amount, category, date and description follow BR-1 to BR-4 of spec 07. The date limit of 365 days ahead counts from the day of the edit.
- **BR-2:** `id`, `user_id` and `created_at` never change. Values for them in the form are ignored.
- **BR-3:** The form shows the stored amount with exactly 2 decimal places: `450.0` becomes `450.00`.
- **BR-4:** Saving without changing anything counts as a successful save.
- **BR-5:** If the same expense is saved from two tabs, the last save wins, without a warning.
- **BR-6:** `start` and `end` in the edit address follow the rules of `validate_date_range`. If either is invalid, or `start` is after `end`, both are dropped. A blank value means no bound.

## 9. Access control

| Action | Visitor | Logged-in user | Record owner | Admin |
| --- | --- | --- | --- | --- |
| Open the edit form | No | No | Yes | No admin role exists |
| Save changes | No | No | Yes | No admin role exists |

- **Enforced in:** `login_required` and `check_csrf` in `app.py`, and `WHERE id = ? AND user_id = ?` in both new queries in `database/db.py`.
- **Visitor without access:** GET redirects to `/login`, whether or not the expense exists. For a POST, `check_csrf` runs first, so a visitor without a valid token gets 400, and one with a valid token is redirected to `/login`.
- **User without permission:** 404, to hide that the record exists.

## 10. Routes and API

| Method | Path | Purpose | Access | Returns |
| --- | --- | --- | --- | --- |
| `GET` | `/expenses/<id>/edit` | Show the filled-in form | Owner | HTML page |
| `POST` | `/expenses/<id>/edit` | Save the changes | Owner | Redirect, or the form with an error |

Both are handled by the existing `edit_expense(id)` view, so `url_for('edit_expense', id=...)` stays valid.

Use this rule, so that an ID too large for SQLite is a 404 instead of an `OverflowError` and a 500:

```text
/expenses/<int(max=9223372036854775807):id>/edit
```

### `GET /expenses/<id>/edit`

- **Input:** `id` in the path; optional `start` and `end` in the query, as text in `YYYY-MM-DD` form.
- **Success:** 200 with `edit_expense.html`.
- **Errors:**

| Status | Cause | Response |
| --- | --- | --- |
| 302 | Not logged in | Redirect to `/login` |
| 404 | Expense missing, owned by someone else, or `id` not a whole number from 0 to 9223372036854775807 | Flask's standard 404 page |

### `POST /expenses/<id>/edit`

- **Input:** `id`, `start` and `end` as for GET, all in the address. Form fields `amount`, `category`, `date`, `description` and `csrf_token`, all text. A missing field counts as blank.
- **Success:** 302 to `/profile`, with `start` and `end` if they were given and valid.
- **Errors:**

| Status | Cause | Response |
| --- | --- | --- |
| 302 | Valid token, but not logged in | Redirect to `/login` |
| 400 | Missing or wrong CSRF token | The existing "Your form expired" page |
| 400 | Invalid field | `edit_expense.html` with the message from section 12 and the submitted values |
| 404 | As for GET, or the expense was deleted before the update ran | Flask's standard 404 page |
| 500 | Database write fails | Flask's standard error page; nothing is changed |

Check in this order: CSRF, login, ownership, fields. An invalid form for someone else's expense is therefore a 404, not a 400.

`login_required` sets `Cache-Control: no-store` on pages and redirects from the view. The 404 page does not get it, and does not need it, because it holds no private data.

## 11. Database changes

No schema changes. The `expenses` table already has every column needed. `amount`, `category`, `date` and `description` are updated; `id`, `user_id` and `created_at` are not.

Changes in `database/db.py`:

| Function | Behaviour |
| --- | --- |
| `get_expense(expense_id, user_id)` (new) | Returns the row's `id`, `amount`, `category`, `date` and `description`, or `None` if no row has that ID and owner |
| `update_expense(expense_id, user_id, amount, category, expense_date, description)` (new) | Updates the row with that ID and owner. Returns `True` if a row matched, else `False` |
| `get_recent_expenses(...)` (changed) | Also selects `id`. Its arguments, order and limit stay the same |

- Both new functions put the ID and the owner in the same SQL statement. `cursor.rowcount == 1` tells whether a row matched. SQLite also counts a row whose values did not change.
- Do not call the update function `edit_expense`, because the view in `app.py` has that name and would replace the import.
- `profile()` copies each row into a dictionary, so `id` reaches the template without a change to the view.

## 12. Validation

Reuse `validate_expense` without changes. Trim whitespace from every field first. It checks in this order and reports only the first problem.

| Field | Required | Rules | Error message |
| --- | --- | --- | --- |
| `amount` | Yes | Not blank | "Enter an amount." |
| `amount` | Yes | A plain number with at most 2 decimal places | "Enter a plain amount, such as 1250 or 1250.50." |
| `amount` | Yes | From 0.01 to 9999999.99 | "Amount must be between ₹0.01 and ₹99,99,999.99." |
| `category` | Yes | One of the seven in `EXPENSE_CATEGORIES` | "Choose a category from the list." |
| `date` | Yes | A real date in exactly `YYYY-MM-DD` form | "Enter a valid date." |
| `date` | Yes | From 2000-01-01 to 365 days after today | "Date must be between 01 Jan 2000 and 27 Dec 2027." |
| `description` | No | At most 200 characters | "Description must be 200 characters or fewer." |

The second date in the range message is the current latest date. The example assumes today is 2026-12-27.

The server always validates. Browser attributes are only a convenience.

## 13. User interface

**Pages, templates and components**

- **Create:** `templates/edit_expense.html` — extends `add_expense.html`, which extends `base.html`. It overrides only the blocks below, so the fields exist in one place.
- **Modify:** `templates/add_expense.html` — wrap the parts that differ in blocks, keeping their present content as the default. The add page's output must not change.
- **Modify:** `templates/profile.html` — a fifth table column.
- **Modify:** `static/css/profile.css` — styles for the link.

The edit page inherits the link to `add_expense.css` and needs no stylesheet of its own.

**What differs between the two pages**

| Part | Add page (default) | Edit page |
| --- | --- | --- |
| Page title | `Add expense — Spendly` | `Edit expense — Spendly` |
| Heading | `Add expense` | `Edit expense` |
| Subtitle | `Record what you spent` | `Change the details of this expense` |
| Form action | `url_for('add_expense')` | `url_for('edit_expense', id=expense_id, start=start, end=end)` |
| Submit button | `Add expense` | `Save changes` |
| "Back to profile" link | `url_for('profile')` | `url_for('profile', start=start, end=end)` |

`url_for` leaves out arguments that are `None`, so `start` and `end` must be `None`, not blank text, when unused.

**Table column on `/profile`**

- Add it last. Its header is `<th scope="col">Actions</th>`. Step 9 can put its delete control in the same cell.
- Each cell is a `<td class="profile-actions">` holding one link with the visible text `Edit`.
- The link goes to `url_for('edit_expense', id=transaction.id, start=date_filter.applied_start, end=date_filter.applied_end)`.
- Its `aria-label` is `Edit <description>, <date>`, such as `Edit Groceries, 02 Dec 2026`. Without a description, use the category: `Edit Food, 02 Dec 2026`.
- Style it like `.auth-switch a`: `--accent`, weight 500, underlined on hover. Add a `:focus-visible` outline of `2px solid var(--accent)`.

**Screen states**

| Screen | Loading | Empty | Error | Success |
| --- | --- | --- | --- | --- |
| Edit expense | Submit button is disabled while sending | Not applicable — always filled in | Message above the form, submitted values kept | Redirect to `/profile` |
| Profile | Not applicable — server-rendered | Existing texts, with no table and no "Edit" links | Existing filter error; the links then carry no dates | `Expense updated.` above the page content |

- **Entry point:** the "Edit" link in each row of the table on `/profile`.
- **Small screens:** the form is one column, at most 440px wide. The table already scrolls sideways inside `.profile-table-wrap`, so the page itself must not.

**Accessibility**

- Labels, `aria-invalid` and `aria-describedby="expense-error"` come from the shared form.
- The `aria-label` tells screen reader users which expense each "Edit" link opens, and starts with the visible text.
- The table link and every field can be reached with the keyboard and show a visible focus.

## 14. Errors and edge cases

| ID | Situation | Expected behaviour |
| --- | --- | --- |
| EC-1 | Expense belongs to another user | 404 for GET and POST, with the same body as EC-2; the expense is unchanged |
| EC-2 | ID does not exist, such as `0` or `999999` | 404 |
| EC-3 | ID is `abc`, `-1` or `9223372036854775808` | 404, from the route rule |
| EC-4 | Expense is deleted while the form is open | Saving gives 404 |
| EC-5 | Several fields are invalid | Only the first problem in section 12's order is shown |
| EC-6 | The user moves the date outside the current filter | Saved; the message confirms it, but the expense is not in the filtered table |
| EC-7 | Description is cleared or only spaces | Stored as `NULL`; `/profile` shows `—` |
| EC-8 | Description is `NULL` | The field opens blank, not with `None` |
| EC-9 | Description contains HTML or quotes | Escaped by Jinja in the field, in the table and in the `aria-label` |
| EC-10 | Stored category is not one of the seven, from data inserted by hand | The select shows `Choose a category`, and the user must choose one to save |
| EC-11 | Stored amount has more than 2 decimals, from data inserted by hand | The form shows it rounded, and saving stores the rounded amount |
| EC-12 | Edit address has `start=2025-02-30`, or `start` after `end` | The form works; links, form action and redirect carry no dates |
| EC-13 | Edit address has only `start` or only `end` | That one date is kept |
| EC-14 | The user double-clicks "Save changes" | The button is disabled after the first submit. Without JavaScript, the same values are saved twice, which changes nothing |
| EC-15 | The user reloads `/profile` after saving | Nothing is saved again, and the message is gone |
| EC-16 | The user logged out in another tab, then submits | 400 with "Your form expired"; nothing is changed |
| EC-17 | The user presses Back after saving | `no-store` makes the browser request the form again, with the new values |

An ID of more than 4,300 digits gives a 500, because Python refuses to convert it before the route rule can reject it. It exposes and changes nothing, and is accepted as it is.

## 15. Security and privacy

- **Main risks:** reading or changing another user's expense by guessing its ID, finding out which IDs exist, and forged requests.
- **Ownership checks:** the user ID comes only from `g.user["id"]`. Every read and update of the expense includes it in the `WHERE` clause. Never load an expense by ID alone.
- **Injection and output:** `?` placeholders in all queries. Autoescaping stays on; no `|safe`.
- **Request forgery:** the existing `check_csrf` hook covers the new POST. GET never changes data.
- **Redirects:** the target is always `url_for('profile')` with two validated dates. Do not accept a return address from the request.
- **Rate limits:** none. The route needs a login and writes one small row that the user owns.
- **Personal data:** no new data is stored. The previous values are overwritten and not kept.
- **Flash message:** the session cookie is signed but not encrypted, so keep it to `Expense updated.`, with no amount or description.
- **Never log:** amounts, descriptions, email addresses or raw form data.

## 16. Performance

- **Expected volume:** up to 5,000 expenses per user, as in spec 05.
- **Pagination:** not applicable — no list is added.
- **Queries to watch:** a GET runs one user lookup and one expense lookup; a successful POST adds one update. Each finds its row by primary key. `/profile` runs no extra queries.
- **Caching:** none.

## 17. Outside services and background work

Not applicable — none are used.

## 18. Configuration and packages

- **Environment variables:** none new.
- **New packages:** No new dependencies.

## 19. Logging and monitoring

- **Log:** at info level after saving, `Updated expense id=%s user id=%s`.
- **Watch after release:** 500 responses on `/expenses/<id>/edit`, `/expenses/add` and `/profile`.

## 20. Files

**Change**

| File | Change |
| --- | --- |
| `database/db.py` | Add `get_expense` and `update_expense`; select `id` in `get_recent_expenses` |
| `app.py` | Replace the `edit_expense` stub and move it below `add_expense`; share the form code between the two views |
| `templates/add_expense.html` | Blocks around the parts that differ |
| `templates/profile.html` | "Actions" column |
| `static/css/profile.css` | Link style |
| `tests/test_profile.py` | `rows_of()` leaves out the actions cell |
| `CLAUDE.md` | Mark `GET /expenses/<id>/edit` as implemented, add the `POST` row, and list `get_expense()` and `update_expense()` |

**Create**

| File | Purpose |
| --- | --- |
| `templates/edit_expense.html` | Edit page |
| `tests/test_edit_expense.py` | Tests for this feature |

## 21. Rules for implementation

- Follow `add_expense()` for the view. Test `request.method != "POST"`, so that a HEAD request is not treated as a submission.
- Put `@login_required` below `@app.route`.
- Move the code both views need into small helpers in `app.py`: one that returns the form options for a given day, and one that reads and trims the four fields. Do not copy the validator, category list or limits.
- Load the expense with `get_expense` before reading the form, and call `abort(404)` if it is `None`. Call `abort(404)` as well if `update_expense` returns `False`.
- Check the range with `validate_date_range`. Do not write a second date check.
- Convert the amount with `float()` only when saving, and pass `description or None`, as `add_expense()` does.
- SQL lives only in `database/db.py`, with `?` placeholders. Use `with closing(get_db()) as conn:` to read, and `with closing(get_db()) as conn, conn:` to write.
- Build every link with `url_for()`.
- Use the design tokens in `static/css/style.css`. No hex colours or inline styles in new code.
- On `/profile`, use a link, not a `<button>`. Add no `<dd>`, and keep `Recent transactions</h2>` intact.
- `rows_of()` in `tests/test_profile.py` is the only existing test code to change. It should skip cells with the `profile-actions` class and still return the other four. Do not weaken any existing assertion.
- The hook in `.claude/settings.json` runs `black` on every `.py` file changed with the Write or Edit tool. `app.py`, `database/db.py` and `tests/test_profile.py` are not in `black` format yet, so the first edit reformats the whole file. Keep that formatting apart from the feature's own changes (step 1 below).
- No new JavaScript is needed.
- Do not change behaviour outside this spec, and do not implement the delete stub.
- Do not add packages.

## 22. Implementation order

1. Run `black` on `app.py`, `database/db.py` and `tests/test_profile.py`, and offer the user a separate commit for it — check: `pytest` passes and the diff holds only formatting.
2. Add `get_expense` and `update_expense`, and select `id` in `get_recent_expenses` — check: both new functions refuse the demo user's expense when given another user's ID, and `pytest` passes.
3. Add the blocks to `add_expense.html` and the shared helpers to `app.py` — check: `tests/test_add_expense.py` passes unchanged.
4. Add `edit_expense.html` and the view — check: a valid form saves and redirects, an invalid one returns 400, and another user's expense returns 404.
5. Add the table column and its style, and update `rows_of()` — check: "Edit" opens the right expense from a filtered page, saving returns to the same filter, and the page does not scroll sideways at 600px.
6. Add the tests and update `CLAUDE.md` — check: `pytest` passes.

## 23. Test plan

| ID | Type | Scenario | Expected result | Covers |
| --- | --- | --- | --- | --- |
| T-1 | Integration | `/profile` with several expenses, one without a description | One "Edit" link per row, each with the right ID and `aria-label`; header `Actions` | FR-1 |
| T-2 | Integration | `/profile` without expenses | No table and no "Edit" link | FR-1 |
| T-3 | Integration | Open the form for ₹450 in Food | 200, `no-store`; fields hold `450.00`, `Food`, the date and the description; title, heading and button match section 13 | FR-2 |
| T-4 | Integration | Open the form for a `NULL` description, and for one containing HTML and quotes | Blank field; then the exact text, escaped | FR-2 |
| T-5 | Integration | Change all four fields | 302 to `/profile`; the row has the new values and the same `id`, `user_id` and `created_at`; every other row is unchanged | FR-3 |
| T-6 | Integration | Post different `id` and `user_id` form fields | Only the expense in the address changes, and its owner stays the same | FR-3 |
| T-7 | Integration | Save without changes | 302, message shown, row unchanged | FR-3, FR-4 |
| T-8 | Integration | Load `/profile` twice after saving | `Expense updated.` on the first load only; totals use the new amount | FR-4 |
| T-9 | Integration | Today fixed at 2026-12-27: one invalid value for each row of section 12 | 400, exact message, `aria-invalid` on that field only, row unchanged | FR-5 |
| T-10 | Integration | Same fixed day: amounts `0.01` and `9999999.99`, dates `2000-01-01` and `2027-12-27`, a 200-character description | Saved | FR-5 |
| T-11 | Integration | Invalid amount, with the other three fields changed | The form holds all four submitted values | FR-6 |
| T-12 | Integration | Blank and spaces-only descriptions | `NULL` in the database; `—` on `/profile` | FR-7 |
| T-13 | Integration | `/profile` filtered by both dates, by one, and by none | The "Edit" links carry exactly those dates | FR-8 |
| T-14 | Integration | Edit address with both dates, and with one | Form action, "Back to profile" and redirect keep them; also after a 400 | FR-8 |
| T-15 | Integration | Edit address with `start=2025-02-30`, `start` after `end`, `start=https://example.com`, and blank values | Form works; redirect is exactly `/profile` | FR-9 |
| T-16 | Integration | Two users: GET, valid POST and invalid POST for the other's expense | 404 each time, with the same body as for ID `999999`; row unchanged | FR-10 |
| T-17 | Integration | IDs `0`, `-1`, `abc` and `9223372036854775808` | 404 | FR-10 |
| T-18 | Integration | Delete the row after opening the form, then save; and make `update_expense` return `False` | 404 both times | FR-10 |
| T-19 | Integration | Visitor sends GET, and POST with CSRF checks off, for a real and a missing expense | Redirect to `/login` each time; row unchanged | FR-11 |
| T-20 | Integration | CSRF on: no token, wrong token, right token | 400, 400, then saved | FR-12 |
| T-21 | Unit | `get_expense` and `update_expense` with the right owner, the wrong owner and a missing ID | Row and `True`; `None` and `False`; `None` and `False` | FR-3, FR-10 |
| T-22 | Integration | Capture logs while saving | IDs are logged; the amount and description are not | FR-3 |
| T-23 | Integration | Make the update fail with a `BEFORE UPDATE` trigger | 500; row unchanged; no message on `/profile` | FR-3 |
| T-24 | Integration | Run `tests/test_add_expense.py` unchanged | Passes | FR-13 |
| T-25 | Manual | Keyboard use, double click, Back after saving, and both pages at 600px | Focus is visible; new values shown after Back; the page does not scroll sideways | FR-1, FR-2 |

- **Test data:** the `app` fixture in `tests/conftest.py`, the `client` fixture from `pytest-flask`, and the helpers in `tests/test_profile.py`, `tests/test_profile_filter.py` and `tests/test_add_expense.py`. The `app` fixture turns CSRF checks off; T-20 must log in first and then turn them on. T-23 must set `PROPAGATE_EXCEPTIONS` to `False`.
- **Regression:** all existing tests must pass, with `rows_of()` as the only change to them apart from formatting. On 2026-12-27, before this feature, 367 tests passed.
- **Command:** `pytest`

## 24. Release and rollback

- **Release:** deploy the code; there is no migration or configuration change.
- **Rollback:** revert the feature's commits. Edits already saved stay, and the earlier values cannot be recovered.

## 25. Assumptions and open questions

**Assumptions**

- **A-1:** The "Edit" link goes in a new last column (confirmed). `rows_of()` in the tests changes because of it.
- **A-2:** The user returns to the same filtered view after saving (confirmed).
- **A-3:** The last save wins when an expense is edited in two tabs (confirmed).
- **A-4:** Another user's expense gives 404, not 403, so that IDs cannot be probed. If 403 is preferred, only the view and its tests change.
- **A-5:** Flask's standard 404 page is good enough, as earlier specs accept its standard 500 page. A styled one would be a separate change for the whole app.
- **A-6:** The date range travels in the address, not in the session, so that two tabs with different filters do not affect each other.
- **A-7:** The column header is `Actions`, so that Step 9 can reuse the column.
- **A-8:** The edit template extends the add template instead of repeating the form. It still extends `base.html` through it, as `CLAUDE.md` requires.
- **A-9:** The time of the last edit is not recorded. Adding it later needs a new column, and earlier edits would have no time.

**Open questions**

None.

## 26. Definition of done

- [ ] Opening `/expenses/1/edit` while logged out redirects to `/login`
- [ ] Every row on `/profile` has an "Edit" link that opens a form with that expense's values
- [ ] Changing 450 to 500 returns to `/profile`, shows `Expense updated.`, and raises the total by ₹50.00
- [ ] Reloading `/profile` removes the message
- [ ] Editing from `/profile?start=2025-03-01&end=2025-03-31` returns to that same address
- [ ] An amount of `0` returns 400, shows `Amount must be between ₹0.01 and ₹99,99,999.99.`, and changes nothing
- [ ] A user who opens or submits another user's edit address gets a 404, and the expense is unchanged
- [ ] `/expenses/9223372036854775808/edit` returns 404
- [ ] A POST without a valid CSRF token returns 400 and changes nothing
- [ ] `/expenses/add` looks and works as before
- [ ] `/expenses/<id>/delete` is still the Step 9 stub
- [ ] All tests pass with `pytest`, with `rows_of()` as the only existing test code changed apart from formatting
