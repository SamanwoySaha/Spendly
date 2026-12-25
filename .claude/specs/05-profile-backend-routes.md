# Spec 05: Profile Backend Routes

| Field | Value |
| --- | --- |
| Status | Draft |
| Size | Standard |
| Branch | `feature/profile-backend-routes` |
| Created | 2026-12-25 |
| Stack | Python 3.10+, Flask 3.1, SQLite (`sqlite3`), Jinja2, plain CSS |

## 1. Overview

`GET /profile` currently shows every logged-in user the same hardcoded name, totals and transactions. This feature connects the page to the database, so each user sees their own account details and their own expenses.

This is Step 5 of the roadmap. The page layout was built in Step 4 (spec 04) for this purpose. No new route is added.

## 2. Goals and non-goals

**Goals**

- The user card shows the logged-in user's name, email, initials and join date.
- Total spent, Transactions, Top category and the category breakdown are calculated from all of the user's expenses.
- The table shows the user's 10 newest expenses.
- Amounts use Indian digit grouping, for example `₹1,00,000.00`.
- A user with no expenses sees a clear empty state.

**Non-goals**

- Adding, editing or deleting expenses (Steps 7 to 9). The stub routes stay as they are.
- Date-range filtering or monthly summaries. They get their own spec.
- Pagination or a "view all" page.
- Editing the profile.
- Changing how amounts are stored (`REAL`).

## 3. Dependencies

- **Requires:** specs 01 (database), 02 (registration), 03 (login and logout) and 04 (profile page design). All are in `main`.
- **Affects:** the `/profile` page; `get_user_by_id`, which also runs on every logged-in request through `load_user`; `tests/test_profile.py`.
- **Blockers:** None. Until Step 7 there is no way to add an expense in the app, so new accounts see the empty state. Use the demo account or the `/seed-expense` command to see data.

## 4. Current state

- `app.py`, `profile()` — protected by `login_required`; builds `user`, `stats`, `transactions` and `categories` from hardcoded values.
- `database/db.py` — has `get_db`, `init_db`, `create_user`, `authenticate_user`, `get_user_by_id` and `seed_db`. Nothing reads expenses. `get_user_by_id` selects `id, name, email` only.
- `templates/profile.html` — renders the four sections. It has no empty state.
- `static/css/profile.css` — page styles. Category colours exist for Food, Transport, Bills, Health, Entertainment, Shopping and Other; any other name falls back to `--ink-faint`.
- `tests/test_profile.py` — asserts the hardcoded values.
- **Pattern to follow:** `get_user_by_id` in `database/db.py` — a parameterised read inside `with closing(get_db()) as conn:`.

## 5. User stories

### US-1: See my spending

As a logged-in user, I want my profile to show my own totals and recent expenses, so that I know where my money went.

Acceptance criteria:

- **Given** I have expenses, **when** I open `/profile`, **then** the totals, categories and table match my records.
- **Given** another user also has expenses, **when** I open `/profile`, **then** none of theirs appear or count.
- **Given** I am not logged in, **when** I open `/profile`, **then** I am redirected to `/login`.

### US-2: Start with no data

As a new user, I want the page to say that I have no expenses, so that I do not mistake it for an error.

Acceptance criteria:

- **Given** I have no expenses, **when** I open `/profile`, **then** I see `₹0.00`, `0`, `None yet` and the empty messages in section 13.
- **Given** my session has expired or my account no longer exists, **when** I open `/profile`, **then** I am redirected to `/login` instead of seeing an empty state.

## 6. User flows

**Main flow**

1. The user logs in, registers, or selects their name in the navigation bar.
2. The system reads the user's account and expenses and renders `/profile`.

**Alternative and failure flows**

- At step 2, if there is no session, or the session's user no longer exists, the system redirects to `/login`.
- At step 2, if the user has no expenses, the system renders the empty state.
- At step 2, if a database read fails, Flask returns its standard 500 page.

## 7. Functional requirements

| ID | Requirement | Priority | Story |
| --- | --- | --- | --- |
| FR-1 | The system must show the logged-in user's name, email, initials and "Member since" date | Must | US-1 |
| FR-2 | The system must show the sum and the count of all the user's expenses | Must | US-1 |
| FR-3 | The system must show each category the user has spent in, with its total, largest first | Must | US-1 |
| FR-4 | The system must show the category with the largest total as "Top category" | Must | US-1 |
| FR-5 | The system must show at most 10 expenses, newest first | Must | US-1 |
| FR-6 | The system must use only the session's user ID to select data | Must | US-1 |
| FR-7 | The system must format every amount with Indian digit grouping and 2 decimals | Must | US-1 |
| FR-8 | The system must show the empty state when the user has no expenses | Must | US-2 |

## 8. Business rules

- **BR-1:** Totals, count, top category and breakdown cover all of the user's expenses, including future-dated ones. There is no date filter.
- **BR-2:** "Total spent" is the sum of the category totals. The transaction count is the sum of the category counts. Both come from the same query result, so they always agree with the breakdown.
- **BR-3:** Categories are ordered by total, descending, then by name, ascending. The first is the top category, so a tie goes to the name that sorts first.
- **BR-4:** Transactions are ordered by `date` descending, then `id` descending. The limit is 10.
- **BR-5:** Amounts have 2 decimals. The last three integer digits form one group and the rest form groups of two. A negative amount has a leading minus (`-₹1,000.00`), and a value that rounds to zero is `₹0.00`.

| Value | Shown as |
| --- | --- |
| 0 | ₹0.00 |
| 999.5 | ₹999.50 |
| 1000 | ₹1,000.00 |
| 6839 | ₹6,839.00 |
| 100000 | ₹1,00,000.00 |
| 12345678.9 | ₹1,23,45,678.90 |

- **BR-6:** Initials are the first letter of the first word and of the last word of the name, upper-cased. A one-word name gives one letter. `Demo User` gives `DU`; `Asha` gives `A`.
- **BR-7:** "Member since" is the date part of `users.created_at`, which is stored in UTC, formatted as `%d %b %Y`. If the value is empty, the line is left out.

## 9. Access control

| Action | Visitor | Logged-in user | Record owner | Admin |
| --- | --- | --- | --- | --- |
| View own profile and expenses | No | Yes | Yes | No admin role exists |
| View another user's expenses | No | No | Not applicable | No admin role exists |

- **Enforced in:** `login_required` in `app.py`, and `WHERE user_id = ?` in every expense query.
- **Visitor without access:** redirected to `/login`.
- **User without permission:** not possible, because the route takes no user or record ID. Query string values such as `?user_id=2` are ignored.

## 10. Routes and API

No new routes.

| Method | Path | Purpose | Access | Returns |
| --- | --- | --- | --- | --- |
| `GET` | `/profile` | Show the user's details and spending | Logged in | HTML page |

### `GET /profile`

- **Input:** none.
- **Success:** 200 with `profile.html` and `Cache-Control: no-store` (already set by `login_required`).
- **Errors:**

| Status | Cause | Response |
| --- | --- | --- |
| 302 | Not logged in | Redirect to `/login` |
| 500 | Database read fails | Flask's standard error page |

## 11. Database changes

No database changes. The existing tables hold everything needed.

The following functions are added or changed in `database/db.py`:

| Function | Returns |
| --- | --- |
| `get_user_by_id(user_id)` (changed) | `id`, `name`, `email`, `created_at`, or `None` |
| `get_category_totals(user_id)` (new) | Rows of `category`, `total` (`SUM(amount)`), `count` (`COUNT(*)`), ordered as in BR-3 |
| `get_recent_expenses(user_id, limit=10)` (new) | Rows of `date`, `description`, `category`, `amount`, ordered as in BR-4 |

## 12. Validation

Not applicable — the route accepts no input.

## 13. User interface

**Pages, templates and components**

- **Create:** none.
- **Modify:** `templates/profile.html` — format amounts with the new `inr` filter, add the empty states, and leave out "Member since" when there is no date.
- **Modify:** `static/css/profile.css` — add a `.profile-empty` class that uses `var(--ink-muted)`.

**Screen states**

| Screen | Loading | Empty | Error | Success |
| --- | --- | --- | --- | --- |
| Profile | Not applicable — server-rendered | See text below | Standard 500 page | Four sections filled with the user's data |

- **Entry point:** login, registration, or the user's name in the navigation bar.
- **Text:**
  - Existing headings and labels stay the same.
  - Top category with no expenses: `None yet`
  - Instead of the transactions table: `No expenses yet.`
  - Instead of the category list: `Nothing to show yet.`
  - An expense with no description: `—`
- **Small screens:** unchanged from Step 4.

**Accessibility**

- The headings stay in the empty state, so both sections remain identifiable.
- The empty state is plain text and does not rely on colour.
- The table keeps its keyboard-focusable scroll region.

## 14. Errors and edge cases

| ID | Situation | Expected behaviour |
| --- | --- | --- |
| EC-1 | No expenses | Empty state; no table and no progress bars; no division by zero |
| EC-2 | More than 10 expenses | Table shows 10; totals and count include all |
| EC-3 | Two categories have equal totals | Ordered by name; the first is the top category |
| EC-4 | Several expenses on one date | Highest `id` first |
| EC-5 | Category outside the seven known names | Shown with the fallback colour |
| EC-6 | `description` is `NULL` or empty | Table shows `—`, never `None` |
| EC-7 | Description or name contains HTML | Shown as text (Jinja autoescaping) |
| EC-8 | Very long description or large total | Table scrolls; stat value wraps |
| EC-9 | Session user was deleted | Redirect to `/login` (existing `load_user` behaviour) |

## 15. Security and privacy

- **Main risks:** one user seeing another user's expenses.
- **Ownership checks:** both expense queries filter by `g.user["id"]`.
- **Injection and output:** `?` placeholders for every value, including the limit; autoescaping stays on; no `|safe`.
- **Request forgery:** not applicable — the route only reads.
- **Rate limits:** not applicable — a login-protected read of the user's own data.
- **Personal data:** displays the user's name, email and spending. Nothing new is stored.
- **Never log:** expense amounts, descriptions or email addresses.

## 16. Performance

- **Expected volume:** up to 5,000 expenses per user.
- **Pagination:** none; the table is capped at 10 rows.
- **Queries to watch:** one account query (already run by `load_user`) and two expense queries per page view. Do not load every expense into Python. No index is added at this volume.
- **Caching:** none.

## 17. Outside services and background work

Not applicable — none are used.

## 18. Configuration and packages

- **Environment variables:** none new.
- **New packages:** No new dependencies. Do not use `locale`, which depends on the locales installed on the host.

## 19. Logging and monitoring

- **Log:** nothing new.
- **Watch after release:** 500 responses on `/profile`.

## 20. Files

**Change**

| File | Change |
| --- | --- |
| `database/db.py` | Add the two expense queries; add `created_at` to `get_user_by_id` and update its docstring |
| `app.py` | Replace the sample data in `profile()` with query results; add the `inr` template filter and small helpers for initials and stats; remove the `date` import if it becomes unused |
| `templates/profile.html` | `inr` filter, empty states, optional join date |
| `static/css/profile.css` | `.profile-empty` |
| `tests/test_profile.py` | Replace assertions on hardcoded data with database-backed tests |
| `CLAUDE.md` | Mark `/profile` as showing real data; remove the warning that `database/db.py` is empty |

**Create**

None.

## 21. Rules for implementation

- SQL lives only in `database/db.py`, with `?` placeholders. No ORM.
- Keep `profile()` to fetching data and rendering. Put shaping and formatting in small helpers.
- Keep the template context names and shapes: `user` (`name`, `email`, `initials`, `member_since` as a `date` or `None`), `stats` (`total_spent`, `transaction_count`, `top_category` or `None`), `transactions` (`date` as a `date`, `description`, `category`, `amount`) and `categories` (`name`, `total`).
- Pass raw numbers to the `<progress>` element's `value` and `max`, not formatted text.
- No inline styles and no hex colours in `profile.html` or `profile.css`.
- Follow PEP 8. Do not change behaviour outside this spec, and do not implement the stub routes.

## 22. Implementation order

1. Add the database functions — check: call them on the demo user; the category totals add up to 6839.
2. Add the `inr` filter — check: the values in BR-5 format as shown.
3. Connect `profile()` to the database — check: the demo account shows `₹6,839.00` and 8 transactions dated in the month the database was seeded.
4. Add the empty states and `.profile-empty` — check: a newly registered account shows them.
5. Rewrite the profile tests and update `CLAUDE.md` — check: `pytest` passes.

## 23. Test plan

| ID | Type | Scenario | Expected result | Covers |
| --- | --- | --- | --- | --- |
| T-1 | Integration | Demo user opens `/profile` | Own name, email, `DU`, ₹6,839.00, 8, Shopping | FR-1, FR-2, FR-4 |
| T-2 | Integration | Newly registered user | Own details, `A` for "Asha", today's UTC date, empty state | FR-1, FR-8 |
| T-3 | Integration | Two users with different expenses, also with `?user_id=` set to the other | Each sees only their own data | FR-6 |
| T-4 | Integration | 12 expenses, some on the same date | 10 rows in BR-4 order; count is 12 and the total includes all | FR-2, FR-5 |
| T-5 | Integration | Categories with tied totals | Order and top category follow BR-3 | FR-3, FR-4 |
| T-6 | Unit | Each value in the BR-5 table, plus a negative | Expected strings | FR-7 |
| T-7 | Integration | `NULL` description and HTML in a description | `—`; markup escaped | FR-5 |
| T-8 | Integration | Visitor opens `/profile` (already in `tests/test_auth.py`) | Redirect to `/login` | FR-6 |

- **Test data:** use the `app` and `client` fixtures in `tests/conftest.py`. Insert extra expenses with `database.db.get_db()`. Seeded expense dates depend on today's date, so build expected dates from the date, never hardcode a month.
- **Keep:** the existing tests for category colours, the navigation link, name escaping and hardcoded styles.
- **Command:** `pytest`

## 24. Release and rollback

- **Release:** deploy the code; there is no migration or configuration change.
- **Rollback:** revert the feature's commits. No data is affected.

## 25. Assumptions and open questions

**Assumptions**

- **A-1:** Totals cover all time (confirmed).
- **A-2:** The table shows the 10 newest expenses (confirmed).
- **A-3:** Amounts use Indian grouping (confirmed).
- **A-4:** Date filtering is left out (confirmed).
- **A-5:** The UTC join date is good enough. In India it can show the previous day for accounts created between 00:00 and 05:30.
- **A-6:** `expenses.date` is always `YYYY-MM-DD`, as written by `seed_db` and `/seed-expense`. Step 7 must validate this; malformed dates are not handled here.

**Open questions**

None.

## 26. Definition of done

- [ ] The demo account shows its own name, `₹6,839.00`, `8` transactions and top category `Shopping` on a freshly seeded database
- [ ] A newly registered account shows its own name and email, `₹0.00`, `0`, `None yet`, `No expenses yet.` and `Nothing to show yet.`
- [ ] With more than 10 expenses, the table has 10 rows and the totals include all of them
- [ ] An amount of 100000 shows as `₹1,00,000.00`
- [ ] A logged-out visit to `/profile` redirects to `/login`
- [ ] One user's expenses never appear on another user's profile
- [ ] No sample data remains in `profile()`
- [ ] All tests pass with `pytest`
- [ ] Login, registration, logout and the navigation link still work
