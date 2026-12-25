# Spec 07: Add Expense

| Field | Value |
| --- | --- |
| Status | Draft |
| Size | Standard |
| Branch | `feature/add-expense` |
| Created | 2026-12-25 |
| Stack | Python 3.10+, Flask 3.1, SQLite (`sqlite3`), Jinja2, plain CSS |

## 1. Overview

This feature lets a logged-in user record an expense: amount, category, date and an optional description. It replaces the stub at `/expenses/add` with a form page, saves the expense to the user's own account, and returns the user to `/profile` with a confirmation message.

Until now the app could only show expenses created by the seed scripts, so a new account always sees an empty profile. The landing page already promises this form: "Category, amount, date, description — all in one simple form."

## 2. Goals and non-goals

**Goals**

- A logged-in user can save an expense from a form reached from `/profile`.
- Saved expenses appear in the existing profile totals, category breakdown and transactions table without changes to those queries.
- Only valid data is stored. Specs 05 and 06 rely on this step to guarantee dates in `YYYY-MM-DD` form.
- The app gains one reusable place to show a one-time message.

**Non-goals**

- Editing or deleting expenses (Steps 8 and 9). Those stubs stay as they are.
- Custom categories. The list in spec 01 is fixed.
- Other currencies, receipts, recurring expenses and bulk import.
- Changing how amounts are stored (`REAL`), or adding constraints to the table.
- Detecting duplicate expenses. Two identical expenses on one day are legitimate.
- Returning to the form after login. `login_required` redirects to `/login`, and login leads to `/profile`, as today.
- A navigation bar link. The entry point is on `/profile` only.

## 3. Dependencies

- **Requires:** specs 01 (tables), 03 (login, CSRF, `login_required`), 05 (profile data) and 06 (`is_iso_date`). All are in `main`.
- **Affects:** `/profile`, which gains a link and may show a message; `templates/base.html`, which gains the message area on every page.
- **Blockers:** None.

## 4. Current state

- `app.py` — `add_expense()` is a stub for `GET /expenses/add`. It returns a raw string and has no `login_required`, so visitors can open it.
- `app.py` — helpers to reuse: `login_required`, `check_csrf`, `csrf_token()`, and `is_iso_date`, which accepts only real dates in exactly `YYYY-MM-DD` form.
- `database/db.py` — `init_db()` already creates the `expenses` table. No function inserts a single expense; only `seed_db()` writes to the table.
- `templates/base.html` — has no message area. Nothing in the app uses `flash()`.
- `templates/profile.html` — the "Recent transactions" card is where the link goes. The table shows the 10 newest expenses by date.
- `static/css/style.css` — has the `.auth-*` form page layout, `.form-group`, `.form-input`, `.btn-primary`, `.btn-submit` and `.auth-error`. It has no `select` rules and no success style.
- `static/js/main.js` — disables the submit button of any form marked `data-single-submit`.
- **Pattern to follow:** `register()` and `validate_registration()` in `app.py`, with `templates/register.html`. One route handles GET and POST, the validator returns the first problem, and an error renders the form again with the submitted values.

## 5. User stories

### US-1: Record an expense

As a logged-in user, I want to save what I spent, so that my totals are up to date.

Acceptance criteria:

- **Given** I am on `/expenses/add`, **when** I submit a valid amount, category and date, **then** I land on `/profile`, see `Expense added.`, and the totals include the expense.
- **Given** I leave the description blank, **when** I submit, **then** the expense is saved and the table shows `—` as its description.
- **Given** I am logged out, **when** I open `/expenses/add`, **then** I am redirected to `/login`.

### US-2: Correct a mistake

As a logged-in user, I want to be told what is wrong with my entry, so that I can fix it without typing everything again.

Acceptance criteria:

- **Given** I enter an amount of `0`, **when** I submit, **then** I see `Amount must be between ₹0.01 and ₹99,99,999.99.`, my other values are kept, and nothing is saved.
- **Given** I choose no category, **when** I submit, **then** I see `Choose a category from the list.` and nothing is saved.

## 6. User flows

**Main flow**

1. The user selects "Add expense" on `/profile`.
2. The system shows the form with today's date filled in.
3. The user fills in the form and selects "Add expense".
4. The system validates the input, saves the expense and redirects to `/profile`.
5. The profile page shows `Expense added.` once.

**Alternative and failure flows**

- At step 3, if the user selects "Back to profile", nothing is saved.
- At step 4, if a value is invalid, the system returns 400 and shows the form with the message and the submitted values.
- At step 4, if the CSRF token is missing or wrong, which includes an expired session, the existing check returns 400 with "Your form expired. Go back, reload the page and try again."

## 7. Functional requirements

| ID | Requirement | Priority | Story |
| --- | --- | --- | --- |
| FR-1 | The system must show the add expense form to logged-in users only | Must | US-1 |
| FR-2 | The system must save a valid expense to the logged-in user's account | Must | US-1 |
| FR-3 | The system must redirect to `/profile` after saving, and show `Expense added.` exactly once | Must | US-1 |
| FR-4 | The system must validate every field as described in section 12, and save nothing if any check fails | Must | US-2 |
| FR-5 | The system must keep the submitted values in the form after an error | Must | US-2 |
| FR-6 | The system must offer exactly the seven categories in BR-2 | Must | US-1 |
| FR-7 | The system must fill in today's date when the form is first opened | Must | US-1 |
| FR-8 | The system must store a blank description as `NULL` | Must | US-1 |
| FR-9 | The profile page must link to the form, whether or not the user has expenses | Must | US-1 |
| FR-10 | The system must reject a POST without a valid CSRF token | Must | US-1 |

## 8. Business rules

- **BR-1:** An amount is from ₹0.01 to ₹99,99,999.99 (`9999999.99`) inclusive, with at most 2 decimal places. Check it as a `Decimal`, and convert it to `float` only when saving.
- **BR-2:** The categories, in this order, are `Food`, `Transport`, `Bills`, `Health`, `Entertainment`, `Shopping` and `Other`. The match is exact, including letter case.
- **BR-3:** A date is from `2000-01-01` to 365 days after today, inclusive. Today is the server's local date, `date.today()`, as in spec 06. If today is 2026-12-25, the latest date is 2027-12-25.
- **BR-4:** Future dates within that limit are allowed and count in the totals straight away, as in specs 05 and 06.
- **BR-5:** The owner is always `g.user["id"]`. A `user_id` in the form or the URL is ignored.
- **BR-6:** Each accepted POST creates one expense.

## 9. Access control

| Action | Visitor | Logged-in user | Record owner | Admin |
| --- | --- | --- | --- | --- |
| Open the form | No | Yes | Not applicable | No admin role exists |
| Add an expense to own account | No | Yes | Not applicable | No admin role exists |
| Add an expense to another account | No | No | Not applicable | No admin role exists |

- **Enforced in:** `login_required` and `check_csrf` in `app.py`.
- **Visitor without access:** GET redirects to `/login`. For a POST, `check_csrf` runs first, so a visitor without a valid token gets 400, and one with a valid token is redirected to `/login`. Nothing is saved in either case.
- **User without permission:** not possible, because the route takes no user or record ID.

## 10. Routes and API

| Method | Path | Purpose | Access | Returns |
| --- | --- | --- | --- | --- |
| `GET` | `/expenses/add` | Show the form | Logged in | HTML page |
| `POST` | `/expenses/add` | Save an expense | Logged in | Redirect, or the form with an error |

Both are handled by the existing `add_expense` view, so `url_for('add_expense')` stays valid.

### `GET /expenses/add`

- **Input:** none. Query parameters are ignored.
- **Success:** 200 with `add_expense.html`.
- **Errors:**

| Status | Cause | Response |
| --- | --- | --- |
| 302 | Not logged in | Redirect to `/login` |

### `POST /expenses/add`

- **Input:** form fields `amount`, `category`, `date`, `description` and `csrf_token`, all text. A missing field counts as blank. If a field is repeated, the first value is used.
- **Success:** 302 to `/profile`.
- **Errors:**

| Status | Cause | Response |
| --- | --- | --- |
| 302 | Valid token, but not logged in | Redirect to `/login` |
| 400 | Invalid field | `add_expense.html` with the message from section 12 and the submitted values |
| 400 | Missing or wrong CSRF token | The existing "Your form expired" page |
| 500 | Database write fails | Flask's standard error page; nothing is saved |

`login_required` already sets `Cache-Control: no-store` on every response from the view.

## 11. Database changes

No schema changes. The existing `expenses` table has every column needed:

| Column | Type | Null | Value written |
| --- | --- | --- | --- |
| `user_id` | INTEGER | No | `g.user["id"]` |
| `amount` | REAL | No | The validated amount as a `float` |
| `category` | TEXT | No | One of the seven categories |
| `date` | TEXT | No | `YYYY-MM-DD` |
| `description` | TEXT | Yes | Trimmed text, or `NULL` if blank |

`id` and `created_at` use their defaults. Existing rows are not affected.

Add one function to `database/db.py`:

| Function | Behaviour |
| --- | --- |
| `create_expense(user_id, amount, category, expense_date, description)` | Inserts one row with a parameterised query and returns its id |

Do not call it `add_expense`, because the view in `app.py` has that name and would replace the import. The argument is `expense_date` because `db.py` imports `date`.

## 12. Validation

Trim whitespace from every field first. Check in this order and report only the first problem.

| Field | Required | Rules | Error message |
| --- | --- | --- | --- |
| `amount` | Yes | Not blank | "Enter an amount." |
| `amount` | Yes | A plain number with at most 2 decimal places | "Enter a plain amount, such as 1250 or 1250.50." |
| `amount` | Yes | From 0.01 to 9999999.99 | "Amount must be between ₹0.01 and ₹99,99,999.99." |
| `category` | Yes | One of the seven categories | "Choose a category from the list." |
| `date` | Yes | A real date in exactly `YYYY-MM-DD` form | "Enter a valid date." |
| `date` | Yes | Within BR-3 | "Date must be between 01 Jan 2000 and 25 Dec 2027." |
| `description` | No | At most 200 characters | "Description must be 200 characters or fewer." |

- The second date in the range message is the current latest date, in `%d %b %Y` form. The example assumes today is 2026-12-25.
- Check the amount's format with a full match on this pattern before converting it:

```text
-?([0-9]+(\.[0-9]{1,2})?|\.[0-9]{1,2})
```

- `float()` or `Decimal()` alone is too lenient. Both accept `nan`, `inf`, `1e5` and `1_000`, and a stored infinity would break `/profile`. The pattern lets a minus sign through so that `-5` gets the range message.
- `.50` is accepted. `5.`, `1,250`, `₹500`, `1e3` and `12.345` are not.

The server always validates. Browser attributes are only a convenience.

## 13. User interface

**Pages, templates and components**

- **Create:** `templates/add_expense.html` — the form page, extending `base.html`.
- **Create:** `static/css/add_expense.css` — a visible focus outline for this page's fields, button and link, and any adjustment the `select` needs to match the other inputs.
- **Modify:** `templates/base.html` — a message area at the top of `<main>`, before the content block.
- **Modify:** `static/css/style.css` — a `.flash-message` style.
- **Modify:** `templates/profile.html` and `static/css/profile.css` — the "Add expense" link.

**Form page, in order**

1. Page title: `Add expense — Spendly`
2. Heading (`h1`, `.auth-title`): `Add expense`. Subtitle (`.auth-subtitle`): `Record what you spent`
3. Error message, if any, with `id="expense-error"`, `role="alert"` and the `.auth-error` class
4. A `POST` form to `url_for('add_expense')` with the hidden `csrf_token` and `data-single-submit`:

| Label | Field |
| --- | --- |
| `Amount (₹)` | `name="amount"`, `type="number"`, `min="0.01"`, `max="9999999.99"`, `step="0.01"`, `inputmode="decimal"`, `required`, `autofocus` |
| `Category` | `<select name="category" required>` with a first option `Choose a category` that has an empty value, then the seven categories |
| `Date` | `name="date"`, `type="date"`, `min` and `max` from BR-3, `required` |
| `Description (optional)` | `name="description"`, `type="text"`, `maxlength="200"` |

5. Submit button (`.btn-submit`): `Add expense`
6. Below the card, in `.auth-switch`: a link to `url_for('profile')` with the text `Back to profile`

Reuse `.auth-section`, `.auth-container`, `.auth-header`, `.auth-card`, `.form-group` and `.form-input`.

**Message area:** show each message from `get_flashed_messages()` in an element with the `.flash-message` class and `role="status"`. Render nothing when there are no messages. Style it with `--accent-light` and `--accent`.

**Screen states**

| Screen | Loading | Empty | Error | Success |
| --- | --- | --- | --- | --- |
| Add expense | Submit button is disabled while sending | Blank fields with today's date | Message above the form, values kept | Redirect to `/profile` |
| Profile | Not applicable — server-rendered | Existing texts, plus the link | Not applicable | `Expense added.` above the page content |

- **Entry point:** a link with the text `Add expense` and the `.btn-primary` class, beside the "Recent transactions" heading on `/profile`. Place it outside the `.profile-empty` paragraph.
- **Small screens:** the form is one column, at most 440px wide. On `/profile`, the link wraps below the heading if there is no room for both.

**Accessibility**

- Every field has a visible `<label>`. The invalid field has `aria-invalid="true"`, and its `aria-describedby` is `expense-error`.
- `.form-input` removes the default outline, so `add_expense.css` adds one with `:focus-visible`.
- The confirmation and the error are stated in words, not only by colour.

## 14. Errors and edge cases

| ID | Situation | Expected behaviour |
| --- | --- | --- |
| EC-1 | Several fields are invalid | Only the first problem in section 12's order is shown |
| EC-2 | Amount is `nan`, `inf`, `1e5`, `1_000`, `1,250`, `12.345` or `५००` | 400 with the plain amount message |
| EC-3 | Amount is `0`, `-5`, `0.00` or `10000000` | 400 with the range message |
| EC-4 | Amount is `0.01` or `9999999.99` | Saved |
| EC-5 | Date is `2026-02-30`, `20261225` or `25/12/2026` | 400 with "Enter a valid date." |
| EC-6 | Category is `food` or `Travel` in a crafted request | 400; the select shows `Choose a category` |
| EC-7 | Description contains HTML | Saved as typed, and escaped by Jinja wherever it is shown |
| EC-8 | Description is only spaces | Stored as `NULL` |
| EC-9 | Description has 200 characters, including Hindi or emoji | Saved. Python counts characters, not bytes |
| EC-10 | Expense is older than the 10 newest | The message and totals confirm it, but it is not in the table |
| EC-11 | The user double-clicks the button | The button is disabled after the first submit, so one expense is saved. Without JavaScript, two may be saved |
| EC-12 | The user reloads `/profile` after saving | Nothing is saved again, and the message is gone |
| EC-13 | The user logged out in another tab, then submits | 400 with "Your form expired"; nothing is saved |
| EC-14 | An invalid amount or date is sent back to its field | The value stays in the HTML, but the browser may show the field blank; the message names the field |
| EC-15 | The user presses Back after saving | `no-store` makes the browser request the form again |

## 15. Security and privacy

- **Main risks:** adding expenses to another account, forged requests, and values that break `/profile`.
- **Ownership checks:** the user ID comes only from `g.user["id"]`.
- **Injection and output:** `?` placeholders in the insert. Autoescaping stays on; no `|safe`.
- **Request forgery:** the existing `check_csrf` hook covers the new POST. The form must send `csrf_token`.
- **Rate limits:** none. The route needs a login and writes one small row to the user's own account.
- **Personal data:** the amount, category, date and description, which `templates/privacy.html` already lists. They are kept until Step 9 allows deletion.
- **Flash message:** it is stored in the session cookie, which is signed but not encrypted. Keep it to `Expense added.`, with no amount or description.
- **Never log:** amounts, descriptions, email addresses or raw form data.

## 16. Performance

- **Expected volume:** up to 5,000 expenses per user, as in spec 05.
- **Pagination:** not applicable — no list is added.
- **Queries to watch:** a successful POST runs one user lookup and one insert.
- **Caching:** none.

## 17. Outside services and background work

Not applicable — none are used.

## 18. Configuration and packages

- **Environment variables:** none new. Flash messages use the existing `SECRET_KEY`.
- **New packages:** No new dependencies. `flash` is part of Flask, and `decimal` is in the standard library.

## 19. Logging and monitoring

- **Log:** at info level after saving, `Added expense id=%s user id=%s`.
- **Watch after release:** 500 responses on `/expenses/add` and `/profile`.

## 20. Files

**Change**

| File | Change |
| --- | --- |
| `database/db.py` | Add `create_expense` |
| `app.py` | Add the category list, limits and validator; replace the `add_expense` stub and move it out of the placeholder section |
| `templates/base.html` | Message area |
| `templates/profile.html` | "Add expense" link |
| `static/css/style.css` | `.flash-message` |
| `static/css/profile.css` | Layout for the heading and link |
| `CLAUDE.md` | Mark `GET /expenses/add` as implemented, add the `POST` row, and list `create_expense()` and `add_expense.css` |

**Create**

| File | Purpose |
| --- | --- |
| `templates/add_expense.html` | Form page |
| `static/css/add_expense.css` | Styles for the form page |
| `tests/test_add_expense.py` | Tests for this feature |

## 21. Rules for implementation

- Follow `register()` for the route and `validate_registration()` for the validator: return `(field, message)` for the first problem, or `(None, None)`.
- Pass today's date to the validator as an argument, so tests can use fixed dates.
- Test `request.method != "POST"`, as `login()` does, so that a HEAD request is not treated as a submission.
- Put `@login_required` below `@app.route`.
- Reuse `is_iso_date`. Do not write a second date parser.
- Keep the category list in one constant in `app.py`, and build the select from it. Leave the sample data in `seed_db` unchanged.
- SQL lives only in `database/db.py`, with `?` placeholders. Close connections with `with closing(get_db()) as conn, conn:`, as `create_user` does.
- Build every link with `url_for()`.
- Use the design tokens in `style.css`. No hex colours or inline styles in new code.
- On `/profile`, keep the markup that tests read: add no `<dd>`, table column or `<button>`, keep `Recent transactions</h2>` intact, and do not put the text `profile-stats` above the stats.
- No new JavaScript is needed.
- Do not call `flash()` in `register`, `login` or `logout`. Tests check their exact session contents.
- Do not change behaviour outside this spec, and do not implement the edit or delete stubs.
- Do not add packages.

## 22. Implementation order

1. Add `create_expense` — check: calling it adds one row for the demo user.
2. Add the category list, limits and validator — check: the values in EC-2 to EC-6 give the messages in section 12.
3. Add the template, styles and route — check: a valid form saves and redirects, and an invalid one returns 400 with the values kept.
4. Add the message area and call `flash()` after saving — check: `Expense added.` appears once and is gone after a reload.
5. Add the link on `/profile` — check: it shows with and without expenses, and at 600px.
6. Add the tests and update `CLAUDE.md` — check: `pytest` passes.

## 23. Test plan

| ID | Type | Scenario | Expected result | Covers |
| --- | --- | --- | --- | --- |
| T-1 | Integration | Visitor sends GET, and POST with CSRF checks off | Redirect to `/login`; no new row | FR-1 |
| T-2 | Integration | Logged-in GET | 200; all four fields with labels; `no-store`; no error; no `None` in any field | FR-1 |
| T-3 | Integration | Valid POST | 302 to `/profile`; one new row with the exact values and the user's id | FR-2, FR-3 |
| T-4 | Integration | Load `/profile` twice after saving | Message on the first load only; totals include the expense | FR-3 |
| T-5 | Integration | Each amount in EC-2 and EC-3, and a blank one | 400, exact message, `aria-invalid` on `amount` only, no new row | FR-4 |
| T-6 | Integration | Amounts `0.01`, `9999999.99`, `.50` and ` 1250.5 ` | Saved with the right value | FR-4 |
| T-7 | Integration | Blank, `food` and `Travel` as the category | 400, exact message, no new row | FR-4, FR-6 |
| T-8 | Integration | Today fixed at 2026-12-25: dates `1999-12-31`, `2027-12-26`, blank, and those in EC-5 | 400, exact message, no new row | FR-4 |
| T-9 | Integration | Same fixed day: dates `2000-01-01` and `2027-12-25` | Saved | FR-4 |
| T-10 | Integration | Description of 200 and of 201 characters | Saved; then 400 with the exact message | FR-4 |
| T-11 | Integration | Invalid amount with other valid values, and HTML in the description | Every value kept, the category still selected, the HTML escaped | FR-5 |
| T-12 | Integration | Read the select's options | The placeholder, then the seven categories in order | FR-6 |
| T-13 | Integration | Open the form with today fixed | The date field holds that day | FR-7 |
| T-14 | Integration | Blank and spaces-only descriptions | `NULL` in the database; `—` on `/profile` | FR-8 |
| T-15 | Integration | `/profile` with and without expenses | One link to `/expenses/add` each time | FR-9 |
| T-16 | Integration | CSRF on: no token, wrong token, right token | 400, 400, then saved | FR-10 |
| T-17 | Integration | Two users; one posts the other's `user_id` | The expense belongs to the logged-in user | FR-2 |
| T-18 | Integration | Capture logs while saving | IDs are logged; the amount and description are not | FR-2 |
| T-19 | Manual | Keyboard use, double click, and the layout at 600px | Focus is visible; one expense saved; no sideways scroll | FR-1 |

- **Test data:** the `app` fixture in `tests/conftest.py` and the `client` fixture from `pytest-flask`. The fixture turns CSRF checks off; T-16 must turn them on. `set_today` in `tests/test_profile_filter.py` shows how to fix today's date.
- **Regression:** the existing test files must pass without changes.
- **Command:** `pytest`

## 24. Release and rollback

- **Release:** deploy the code; there is no migration or configuration change.
- **Rollback:** revert the feature's commits. Expenses already added stay in the table and still show on `/profile`.

## 25. Assumptions and open questions

**Assumptions**

- **A-1:** After saving, the user goes to `/profile` and sees a one-time message (confirmed).
- **A-2:** Future dates are allowed, up to one year ahead, and the earliest date is 2000-01-01 (confirmed). "One year" is taken as 365 days.
- **A-3:** The largest amount is ₹99,99,999.99 (confirmed).
- **A-4:** The entry point is on `/profile` only (confirmed).
- **A-5:** The description is optional and at most 200 characters. The column allows `NULL`, and the profile table already shows `—` for it. If the limit is wrong, only the validator, the `maxlength` and the message change.
- **A-6:** The confirmation is `Expense added.`, without the amount, to keep private data out of the cookie.
- **A-7:** The server's local date is good enough for the default date. On a server set to UTC, users in India would see the previous day filled in between 00:00 and 05:30, and can change it.
- **A-8:** Amounts with commas are rejected with a message instead of being cleaned up.

**Open questions**

None.

## 26. Definition of done

- [ ] Opening `/expenses/add` while logged out redirects to `/login`
- [ ] The "Add expense" link on `/profile` opens the form with today's date filled in
- [ ] Saving 450 in Food returns to `/profile`, shows `Expense added.`, and raises the total by ₹450.00
- [ ] Reloading `/profile` removes the message and adds no expense
- [ ] An amount of `0` returns 400 and shows `Amount must be between ₹0.01 and ₹99,99,999.99.`
- [ ] A crafted amount of `inf` returns 400, and `/profile` still loads
- [ ] A crafted category of `Travel` returns 400 and shows `Choose a category from the list.`
- [ ] A date of `2026-02-30` returns 400 and shows `Enter a valid date.`
- [ ] After an error, the other values are still in the form and nothing is saved
- [ ] A POST without a valid CSRF token returns 400 and saves nothing
- [ ] A user cannot add an expense to another account
- [ ] All tests pass with `pytest`, with the existing test files unchanged
- [ ] The profile date filter works as before
