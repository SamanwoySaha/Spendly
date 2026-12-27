# Spec 09: Delete Expense

| Field | Value |
| --- | --- |
| Status | Draft |
| Size | Standard |
| Branch | `feature/delete-expense` |
| Created | 2026-12-27 |
| Stack | Python 3.10+, Flask 3.1, SQLite (`sqlite3`), Jinja2, plain CSS |

## 1. Overview

This feature lets a logged-in user remove an expense they no longer want, such as a duplicate. Each row of the "Recent transactions" table on `/profile` gets a "Delete" link next to "Edit". It opens a page that shows the expense and asks for confirmation. Confirming removes the expense for good and returns the user to the profile page, with the same date filter and a confirmation message.

Since specs 07 and 08, users can add and correct expenses, but cannot remove one. This replaces the last stub, `/expenses/<id>/delete` (Step 9). The stub accepts GET, and GET must never delete anything, so the deletion itself is a POST.

## 2. Goals and non-goals

**Goals**

- A user can delete any of their own expenses listed on `/profile`.
- Nothing is deleted until the user has seen the expense and confirmed.
- A user cannot delete another user's expense, or find out whether it exists.
- The user returns to the date range they were looking at.

**Non-goals**

- Undo, a recycle bin, or a record of deleted expenses. Deletion is final.
- Deleting several expenses at once.
- A "Delete" link on the edit page. The table on `/profile` is the only entry point.
- A dialog on the profile page. The confirmation is a page of its own and needs no JavaScript.
- Deleting an account.
- Returning to the confirmation page after login. Login leads to `/profile`, as today.

## 3. Dependencies

- **Requires:** specs 01 (tables), 03 (login, CSRF, `login_required`), 05 and 06 (profile data and date filter), 07 (flash messages) and 08 (`get_expense`, `applied_date_range`, the "Actions" column). All are in `main`.
- **Affects:** `/profile`, whose "Actions" cells gain a second link.
- **Blockers:** None.

## 4. Current state

- `app.py` — `delete_expense(id)` is a GET-only stub, alone in the "Placeholder routes" section. It returns a raw string, has no `login_required`, and uses the plain `<int:id>` rule.
- `app.py` — `edit_expense(id)` loads the expense with `get_expense(id, user_id)`, calls `abort(404)` if it is `None`, and keeps the date range with `applied_date_range(start, end)`.
- `app.py` — the `inr` template filter formats amounts, such as `₹450.00`.
- `database/db.py` — `get_expense(expense_id, user_id)` returns `id`, `amount`, `category`, `date` and `description`, or `None`. No function deletes an expense.
- `database/db.py` — `expenses.id` is `AUTOINCREMENT`, so SQLite never gives a deleted ID to a new expense. No table refers to `expenses`.
- `templates/profile.html` — the last cell of each row is `<td class="profile-actions">` and holds only the "Edit" link.
- `static/css/profile.css` — `.profile-actions a` sets the link colour, weight, hover underline and focus outline.
- `static/css/style.css` — has `.auth-*` page styles, `.btn-submit`, and the `--danger` token. There is no style for a destructive button.
- `static/js/main.js` — disables the submit button of any form marked `data-single-submit` after the first submit.
- `tests/test_edit_expense.py` — `test_every_profile_row_has_its_own_edit_link` asserts `cell.text == "Edit"`, which a second link breaks.
- `tests/test_profile.py` — `rows_of()` already skips cells whose HTML contains `class="profile-actions"`.
- **Pattern to follow:** `edit_expense()` in `app.py` with `templates/add_expense.html`.

## 5. User stories

### US-1: Delete an expense

As a logged-in user, I want to delete an expense I saved by mistake, so that my totals are right.

Acceptance criteria:

- **Given** I have an expense on `/profile`, **when** I select its "Delete" link, **then** I see its amount, category, date and description, and it is not deleted yet.
- **Given** the confirmation page is open, **when** I select "Delete expense", **then** I land on `/profile`, see `Expense deleted.`, and the table and totals no longer include it.
- **Given** the confirmation page is open, **when** I select "Back to profile", **then** nothing is deleted.
- **Given** the expense was already deleted in another tab, **when** I select "Delete expense", **then** I get a 404 page.

### US-2: Keep my place

As a logged-in user, I want to return to the period I was looking at, so that I can remove several older expenses in a row.

Acceptance criteria:

- **Given** `/profile` is filtered to 1–31 March 2025, **when** I delete an expense from it, **then** I return to `/profile?start=2025-03-01&end=2025-03-31`.
- **Given** the same filter, **when** I select "Back to profile" instead, **then** I return to the same address.
- **Given** the delete address has an invalid `start` or `end`, **when** I confirm, **then** I return to `/profile` without a filter.

### US-3: Keep my expenses safe

As a user, I want nobody else to be able to see or delete my expenses.

Acceptance criteria:

- **Given** an expense belongs to someone else, **when** I open or submit its delete address, **then** I get the same 404 page as for an expense that does not exist, and it is still there.
- **Given** I am logged out, **when** I open any delete address, **then** I am redirected to `/login`.
- **Given** another site sends a delete request without my form token, **when** it arrives, **then** it gets a 400 and nothing is deleted.

## 6. User flows

**Main flow**

1. The user selects "Delete" in a row on `/profile`.
2. The system finds the expense, checks that the user owns it, and shows the confirmation page.
3. The user selects "Delete expense".
4. The system deletes the expense and redirects to `/profile` with the same date range.
5. The profile page shows `Expense deleted.` once.

**Alternative and failure flows**

- At step 2, if the expense is missing or belongs to someone else, the system returns 404.
- At step 3, if the user selects "Back to profile", nothing is deleted.
- At step 4, if the expense no longer exists, the system returns 404.
- At step 4, if the CSRF token is missing or wrong, the existing check returns 400 with "Your form expired. Go back, reload the page and try again."

## 7. Functional requirements

| ID | Requirement | Priority | Story |
| --- | --- | --- | --- |
| FR-1 | Each row of the transactions table must have a "Delete" link to that expense's confirmation page | Must | US-1 |
| FR-2 | The confirmation page must show the expense's amount, category, date and description | Must | US-1 |
| FR-3 | A GET or HEAD request must never delete anything | Must | US-1 |
| FR-4 | A confirmed POST must delete that one expense, and change nothing else in the database | Must | US-1 |
| FR-5 | After deleting, the system must redirect to `/profile` and show `Expense deleted.` exactly once | Must | US-1 |
| FR-6 | The date range applied on `/profile` must be kept through the link, the confirmation page, "Back to profile" and the redirect | Must | US-2 |
| FR-7 | An invalid date range in the delete address must be ignored | Must | US-2 |
| FR-8 | Another user's expense and a missing expense must give the same 404 response, for GET and POST | Must | US-3 |
| FR-9 | Visitors must not reach the confirmation page or delete an expense | Must | US-3 |
| FR-10 | The system must reject a POST without a valid CSRF token | Must | US-3 |
| FR-11 | The "Edit" link and the edit page must work as they did before | Must | US-1 |

## 8. Business rules

- **BR-1:** Deletion is permanent. The row is removed from `expenses`, not marked.
- **BR-2:** Only the ID in the address decides which expense is deleted. An `id` or `user_id` in the form is ignored.
- **BR-3:** Any of the user's own expenses can be deleted, whatever its date, amount or category.
- **BR-4:** A deleted ID is never used again, so an old confirmation page cannot delete a newer expense.
- **BR-5:** Deleting an expense that is already gone gives 404, not a success message.
- **BR-6:** `start` and `end` follow the rules of `applied_date_range`. If either is invalid, or `start` is after `end`, both are dropped. A blank value means no bound.

## 9. Access control

| Action | Visitor | Logged-in user | Record owner | Admin |
| --- | --- | --- | --- | --- |
| Open the confirmation page | No | No | Yes | No admin role exists |
| Delete the expense | No | No | Yes | No admin role exists |

- **Enforced in:** `login_required` and `check_csrf` in `app.py`, and `WHERE id = ? AND user_id = ?` in `get_expense` and the new delete query in `database/db.py`.
- **Visitor without access:** GET redirects to `/login`, whether or not the expense exists. For a POST, `check_csrf` runs first, so a visitor without a valid token gets 400, and one with a valid token is redirected to `/login`.
- **User without permission:** 404, to hide that the record exists.

## 10. Routes and API

| Method | Path | Purpose | Access | Returns |
| --- | --- | --- | --- | --- |
| `GET` | `/expenses/<id>/delete` | Show the expense and ask for confirmation | Owner | HTML page |
| `POST` | `/expenses/<id>/delete` | Delete the expense | Owner | Redirect |

Both are handled by the existing `delete_expense(id)` view, so its endpoint name stays the same. Use the same rule as the edit route, so that an ID too large for SQLite is a 404 instead of a 500:

```text
/expenses/<int(max=9223372036854775807):id>/delete
```

### `GET /expenses/<id>/delete`

- **Input:** `id` in the path; optional `start` and `end` in the query, as text in `YYYY-MM-DD` form.
- **Success:** 200 with `delete_expense.html`.
- **Errors:**

| Status | Cause | Response |
| --- | --- | --- |
| 302 | Not logged in | Redirect to `/login` |
| 404 | Expense missing, owned by someone else, or `id` not a whole number from 0 to 9223372036854775807 | Flask's standard 404 page |

### `POST /expenses/<id>/delete`

- **Input:** `id`, `start` and `end` as for GET, all in the address. One form field, `csrf_token`.
- **Success:** 302 to `/profile`, with `start` and `end` if they were given and valid.
- **Errors:**

| Status | Cause | Response |
| --- | --- | --- |
| 302 | Valid token, but not logged in | Redirect to `/login` |
| 400 | Missing or wrong CSRF token | The existing "Your form expired" page |
| 404 | As for GET, or the expense was already deleted | Flask's standard 404 page |
| 500 | Database write fails | Flask's standard error page; nothing is deleted |

`login_required` sets `Cache-Control: no-store` on the page and the redirect. The 404 page does not get it, and does not need it, because it holds no private data.

## 11. Database changes

No schema changes, and no migration. Nothing refers to `expenses`, so deleting a row leaves no orphans.

Change in `database/db.py`:

| Function | Behaviour |
| --- | --- |
| `remove_expense(expense_id, user_id)` (new) | Deletes the row with that ID and owner. Returns `True` if a row was deleted, else `False` |

- Put the ID and the owner in the same `DELETE` statement, and return `cursor.rowcount == 1`, as `update_expense` does.
- Do not call it `delete_expense`, because the view in `app.py` has that name and would replace the import.

## 12. Validation

The form has no fields to fill in. The inputs are checked as follows, always on the server:

| Field | Required | Rules | Error message |
| --- | --- | --- | --- |
| `id` | Yes | Whole number from 0 to 9223372036854775807, and an expense the user owns | Flask's standard 404 page |
| `start`, `end` | No | Checked by `applied_date_range` | None; invalid dates are dropped |
| `csrf_token` | Yes | Checked by `check_csrf` | "Your form expired. Go back, reload the page and try again." |

## 13. User interface

**Pages, templates and components**

- **Create:** `templates/delete_expense.html` — the confirmation page. It extends `base.html`.
- **Create:** `static/css/delete_expense.css` — the expense details, the red button and the focus outline.
- **Modify:** `templates/profile.html` — a second link in the "Actions" cell.
- **Modify:** `static/css/profile.css` — colour and spacing of that link.

**Link on `/profile`**

- Put it after "Edit" in the same cell, with whitespace between the two in the HTML. Its visible text is `Delete`.
- Keep the cell's opening tag exactly `<td class="profile-actions">`, because `rows_of()` in the tests searches for that class attribute. The column header stays `Actions`.
- It goes to `url_for('delete_expense', id=transaction.id, start=date_filter.applied_start, end=date_filter.applied_end)`.
- Its `aria-label` is `Delete <description>, <date>`, such as `Delete Groceries, 02 Dec 2026`. Without a description, use the category: `Delete Food, 02 Dec 2026`.
- Give it the class `profile-delete`, coloured `--danger`, with a `0.75rem` gap from "Edit". It inherits weight, hover underline and focus outline from `.profile-actions a`. The two links stay on one line.

**Confirmation page**

Use the same layout classes as `add_expense.html`: `auth-section`, `auth-container`, `auth-header`, `auth-card` and `auth-switch`.

| Part | Content |
| --- | --- |
| Page title | `Delete expense — Spendly` |
| Heading (`h1`) | `Delete this expense?` |
| Subtitle | `This cannot be undone.` |
| Details | A `<dl>` with `Amount`, `Category`, `Date` and `Description`, in that order |
| Form | `method="POST"`, `data-single-submit`, and the hidden `csrf_token`; its action is `url_for('delete_expense', id=expense.id, start=start, end=end)` |
| Submit button | `Delete expense` |
| Link below the card | `Back to profile`, to `url_for('profile', start=start, end=end)` |

- Format the details as the table does: the amount with the `inr` filter, the date as `%d %b %Y`, and `—` for an empty description.
- A long description must wrap inside the card (`overflow-wrap: anywhere`).
- The button is `.btn-submit` plus the class `btn-delete`: background `--danger`, and `--ink` on hover. `.btn-submit:hover` would otherwise turn it green.
- Do not add `autofocus` to the button, so that pressing Enter by accident deletes nothing.
- `url_for` leaves out arguments that are `None`, so `start` and `end` must be `None`, not blank text, when unused.

**Screen states**

| Screen | Loading | Empty | Error | Success |
| --- | --- | --- | --- | --- |
| Delete expense | Button is disabled while sending | Not applicable — always shows one expense | Standard 404 or 400 page | Redirect to `/profile` |
| Profile | Not applicable — server-rendered | Existing texts, with no table and no links | Existing filter error; the links then carry no dates | `Expense deleted.` above the page content |

- **Entry point:** the "Delete" link in each row of the table on `/profile`.
- **Small screens:** the confirmation page is one column, at most 440px wide. The table scrolls sideways inside `.profile-table-wrap`, so the page itself must not.

**Accessibility**

- The `aria-label` tells screen reader users which expense each link deletes, and starts with the visible text.
- The words "Delete" and "This cannot be undone." carry the warning, so red is not the only sign.
- The links and the button can be reached with the keyboard and show a `2px solid var(--accent)` outline on `:focus-visible`.

## 14. Errors and edge cases

| ID | Situation | Expected behaviour |
| --- | --- | --- |
| EC-1 | Expense belongs to another user | 404 for GET and POST, with the same body as EC-2; the expense is still there |
| EC-2 | ID does not exist, such as `0` or `999999` | 404 |
| EC-3 | ID is `abc`, `-1`, `1.5` or `9223372036854775808` | 404, from the route rule |
| EC-4 | Expense was deleted in another tab, then the user confirms | 404; nothing else changes |
| EC-5 | Expense was edited in another tab while the confirmation page was open | It is deleted, even though the page shows the old values |
| EC-6 | The user double-clicks "Delete expense" | The button is disabled after the first submit. Without JavaScript, the second request may show a 404, although the expense was deleted |
| EC-7 | The user reloads `/profile` after deleting | Nothing more is deleted, and the message is gone |
| EC-8 | The user presses Back after deleting | `no-store` makes the browser request the confirmation page again, which gives 404 |
| EC-9 | The user logged out in another tab, then confirms | 400 with "Your form expired"; nothing is deleted |
| EC-10 | It was the user's only expense | `/profile` shows `No expenses yet.` and a total of `₹0.00` |
| EC-11 | It was the only expense in the current filter | `/profile` keeps the filter and shows `No expenses in this period.` |
| EC-12 | The user has more than 10 expenses in the range | The next older one moves into the table |
| EC-13 | Description is `NULL` | The page shows `—`, not `None` |
| EC-14 | Description contains HTML or quotes | Escaped by Jinja on the page and in the `aria-label` |
| EC-15 | Delete address has `start=2025-02-30`, or `start` after `end` | The page works; form action, link and redirect carry no dates |
| EC-16 | Delete address has only `start` or only `end` | That one date is kept |

As on the edit route, an ID of more than 4,300 digits gives a 500, because Python refuses to convert it. It exposes and changes nothing, and is accepted as it is.

## 15. Security and privacy

- **Main risks:** deleting another user's expense by guessing its ID, finding out which IDs exist, and forged requests.
- **Ownership checks:** the user ID comes only from `g.user["id"]`, and is in the `WHERE` clause of both queries. Never load or delete an expense by ID alone.
- **Request forgery:** the existing `check_csrf` hook covers the POST. GET only shows the page, so a link, an image tag or a browser that preloads links cannot delete anything.
- **Injection and output:** `?` placeholders in the query. Autoescaping stays on; no `|safe`.
- **Redirects:** the target is always `url_for('profile')` with two validated dates. Do not accept a return address from the request.
- **Rate limits:** none. The route needs a login and removes one row that the user owns.
- **Personal data:** the row is removed. SQLite may leave its bytes in unused parts of the database file until they are overwritten. This is accepted; do not run `VACUUM`.
- **Flash message:** the session cookie is signed but not encrypted, so keep it to `Expense deleted.`, with no amount or description.
- **Never log:** amounts, descriptions, email addresses or raw form data.

## 16. Performance

- **Expected volume:** up to 5,000 expenses per user, as in spec 05.
- **Pagination:** not applicable — no list is added.
- **Queries to watch:** a GET runs one user lookup and one expense lookup. A POST runs one user lookup and one delete. Each finds its row by primary key. `/profile` runs no extra queries.
- **Caching:** none.

## 17. Outside services and background work

Not applicable — none are used.

## 18. Configuration and packages

- **Environment variables:** none new.
- **New packages:** No new dependencies.

## 19. Logging and monitoring

- **Log:** at info level after deleting, `Deleted expense id=%s user id=%s`.
- **Watch after release:** 500 responses on `/expenses/<id>/delete` and `/profile`.

## 20. Files

**Change**

| File | Change |
| --- | --- |
| `database/db.py` | Add `remove_expense` |
| `app.py` | Replace the `delete_expense` stub, move it below `edit_expense`, and remove the empty "Placeholder routes" heading |
| `templates/profile.html` | "Delete" link |
| `static/css/profile.css` | Link colour and spacing |
| `tests/test_edit_expense.py` | One assertion: the cell's text becomes `Edit Delete` |
| `CLAUDE.md` | Mark `GET /expenses/<id>/delete` as implemented, add the `POST` row, and list `remove_expense()` and `delete_expense.css` |

**Create**

| File | Purpose |
| --- | --- |
| `templates/delete_expense.html` | Confirmation page |
| `static/css/delete_expense.css` | Its styles |
| `tests/test_delete_expense.py` | Tests for this feature |

## 21. Rules for implementation

- Follow `edit_expense()` for the view, with `@login_required` below `@app.route`.
- Delete only when `request.method == "POST"`, so that a HEAD request is treated like GET.
- For a POST, call `remove_expense(id, g.user["id"])` directly and `abort(404)` if it returns `False`. For a GET, call `get_expense` and `abort(404)` if it is `None`.
- Get the range from `applied_date_range`. Do not write a second date check.
- Pass the date to the template as a `date` object, as `profile()` does.
- SQL lives only in `database/db.py`, with `?` placeholders. Write with `with closing(get_db()) as conn, conn:`.
- Build every link with `url_for()`.
- Use the design tokens in `static/css/style.css`. No hex colours or inline styles.
- On `/profile`, use a link, not a `<button>` or a form.
- The assertion `cell.text == "Edit"` in `tests/test_edit_expense.py` is the only existing test code to change. Do not weaken any other.
- The hook in `.claude/settings.json` runs `black` on every `.py` file changed with the Write or Edit tool. `app.py`, `database/db.py` and `tests/test_edit_expense.py` are already in that format.
- No new JavaScript is needed.
- Do not change behaviour outside this spec, and do not add packages.

## 22. Implementation order

1. Add `remove_expense` — check: it returns `False` and deletes nothing when given another user's ID.
2. Add the template, its stylesheet and the view — check: GET shows the expense and deletes nothing, POST deletes it and redirects, and another user's expense returns 404.
3. Add the link to `/profile` with its style, and update the one assertion — check: "Delete" opens the right expense from a filtered page, deleting returns to the same filter, and the page does not scroll sideways at 600px.
4. Add the tests and update `CLAUDE.md` — check: `pytest` passes.

## 23. Test plan

| ID | Type | Scenario | Expected result | Covers |
| --- | --- | --- | --- | --- |
| T-1 | Integration | `/profile` with several expenses, one without a description | One "Delete" link per row, after "Edit", each with the right ID and `aria-label` | FR-1 |
| T-2 | Integration | `/profile` without expenses | No table and no "Delete" link | FR-1 |
| T-3 | Integration | Open the page for ₹450 in Food | 200, `no-store`; it shows `₹450.00`, `Food`, the date and the description; title, heading, subtitle, button and link match section 13 | FR-2 |
| T-4 | Integration | Open the page for a `NULL` description, and for one containing HTML and quotes | `—`; then the exact text, escaped, also in the link on `/profile` | FR-2 |
| T-5 | Integration | GET and HEAD, with and without `csrf_token` in the query | Every row is unchanged | FR-3 |
| T-6 | Integration | Confirm for one of several expenses | 302 to `/profile`; that row is gone; every other row, of this user and others, is unchanged | FR-4 |
| T-7 | Integration | Post different `id` and `user_id` form fields | Only the expense in the address is deleted | FR-4 |
| T-8 | Integration | Load `/profile` twice after deleting | `Expense deleted.` on the first load only; table, total, count and category totals leave the expense out | FR-5 |
| T-9 | Integration | Delete the only expense, and the only one in a filter | `No expenses yet.` and `₹0.00`; then `No expenses in this period.` | FR-5 |
| T-10 | Integration | Delete one of 11 expenses | The oldest one appears in the table | FR-5 |
| T-11 | Integration | `/profile` filtered by both dates, by one, by none, and with an invalid filter | The "Delete" links carry exactly the applied dates | FR-6 |
| T-12 | Integration | Delete address with both dates, and with one | Form action, "Back to profile" and redirect keep them | FR-6 |
| T-13 | Integration | Delete address with `start=2025-02-30`, `start` after `end`, `start=https://example.com`, and blank values | Page works; redirect is exactly `/profile` | FR-7 |
| T-14 | Integration | Two users: GET and POST for the other's expense | 404 each time, with the same body as for ID `999999`; the row is still there | FR-8 |
| T-15 | Integration | IDs `0`, `-1`, `abc`, `1.5` and `9223372036854775808`, with GET and POST | 404; nothing is deleted | FR-8 |
| T-16 | Integration | Post twice for the same expense | 302, then 404; only one row is gone and only one message is shown | FR-4, FR-8 |
| T-17 | Integration | Visitor sends GET, and POST with CSRF checks off, for a real and a missing expense | Redirect to `/login` each time; nothing is deleted | FR-9 |
| T-18 | Integration | CSRF on: no token, wrong token, right token; and a token from before logout | 400, 400, then deleted; 400 | FR-10 |
| T-19 | Unit | `remove_expense` with the wrong owner, a missing ID, the right owner, and the right owner again | `False`, `False`, `True`, `False` | FR-4, FR-8 |
| T-20 | Integration | Capture logs while deleting, and read the session | IDs are logged; the amount and description are in neither | FR-4 |
| T-21 | Integration | Make the delete fail with a `BEFORE DELETE` trigger that raises `ABORT` | 500; the row is still there; no message on `/profile` | FR-4 |
| T-22 | Integration | Delete the newest expense, then add another | The new expense has a different ID | FR-4 |
| T-23 | Integration | Run `tests/test_edit_expense.py` with its one changed assertion | Passes | FR-11 |
| T-24 | Manual | Keyboard use, double click, Back after deleting, a 200-character description without spaces, and both pages at 600px | Focus is visible; one deletion; 404 after Back; the text wraps; the page does not scroll sideways | FR-1, FR-2 |

- **Test data:** the `app` fixture in `tests/conftest.py`, the `client` fixture from `pytest-flask`, and the helpers in `tests/test_profile.py`, `tests/test_profile_filter.py`, `tests/test_add_expense.py` and `tests/test_edit_expense.py`. The `app` fixture turns CSRF checks off; T-18 must log in first and then turn them on. T-21 must set `PROPAGATE_EXCEPTIONS` to `False`.
- **Regression:** all existing tests must pass, with the one assertion as the only change to them. On 2026-12-27, before this feature, 508 tests passed.
- **Command:** `pytest`. The full run took about 4 minutes; while working, run `pytest tests/test_delete_expense.py`.

## 24. Release and rollback

- **Release:** deploy the code; there is no migration or configuration change.
- **Rollback:** revert the feature's commits. Expenses already deleted can only come back from a copy of the database file.

## 25. Assumptions and open questions

**Assumptions**

- **A-1:** Confirmation is a separate page, not a dialog (confirmed).
- **A-2:** Deletion removes the row, with no way to restore it (confirmed). Adding a restore later would need a new column and a change to every expense query.
- **A-3:** The table on `/profile` is the only entry point (confirmed).
- **A-4:** The user returns to the same filtered view after deleting, as after editing in spec 08.
- **A-5:** Deleting an expense that is already gone gives 404, as saving one does in spec 08. If a friendlier message is preferred, only the view and its tests change.
- **A-6:** An expense that was edited after the confirmation page opened is still deleted, without a warning. This matches "the last save wins" in spec 08.
- **A-7:** The page has a stylesheet of its own, because `CLAUDE.md` asks for page-specific styles in a separate file.

**Open questions**

None.

## 26. Definition of done

- [ ] Opening `/expenses/1/delete` while logged out redirects to `/login`
- [ ] Every row on `/profile` has a "Delete" link that opens a page with that expense's details
- [ ] Opening that page, reloading it, or selecting "Back to profile" deletes nothing
- [ ] Deleting a ₹450.00 expense returns to `/profile`, shows `Expense deleted.`, and lowers the total by ₹450.00
- [ ] Reloading `/profile` removes the message
- [ ] Deleting from `/profile?start=2025-03-01&end=2025-03-31` returns to that same address
- [ ] A user who opens or submits another user's delete address gets a 404, and the expense is still there
- [ ] `/expenses/9223372036854775808/delete` returns 404
- [ ] A POST without a valid CSRF token returns 400 and deletes nothing
- [ ] The "Edit" link and the edit page work as before
- [ ] No route in `app.py` returns a "coming in Step" text
- [ ] All tests pass with `pytest`, with one assertion as the only existing test code changed
