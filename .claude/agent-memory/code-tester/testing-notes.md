---
name: testing-notes
description: Reusable test helpers, how to fix "today", parse HTML, and pitfalls with CSRF, forms and failed writes in Spendly tests
metadata:
  type: project
---

- `tests/test_profile.py` has importable helpers (`login`, `register`, `add_expenses`, `rows_of`, `stats_of`, `categories_of`, `shown`).
- `tests/test_profile_filter.py` has a `Page` HTML parser (stdlib) for attributes, labels and ARIA, and a `set_today` fixture that patches `app.date` to fix `date.today()` for route tests.
- `Page.field()` finds only `<input>`; `tests/test_add_expense.py` has `field_of` (input or select), `options_of`, `flashes` and `token_from`.
- `register(client, ...)` on an already logged-in client (e.g. after the `user_id` fixture) creates nothing and returns the current user's id. For a second user use `db.create_user(name, email, password)` or another `app.test_client()`.
- CSRF tests: log in or register before setting `CSRF_ENABLED` to True, or the helper fails silently. The logged-in layout may hold a second `csrf_token` (logout form), so scope lookups to the form.
- `tests/test_add_expense.py` `assert_error(response, field, message)` works for any expense form; `save`, `assert_rejected` and `DATE_RANGE` there are tied to the add page. `tests/test_edit_expense.py` has `all_rows` (includes `created_at`).
- `tests/test_edit_expense.py` also has `add` (one row, returns id), `split`, `back_link`, `assert_not_found` and the `expense_id` fixture (import `user_id` too).
- `HEX_COLOUR` (test_profile.py) also matches numeric HTML entities; strip `&#...;` before using it on a template.
- A `BEFORE UPDATE` trigger with `RAISE(IGNORE)` makes a real update match no row.
- A real failed insert without mocking: create a `BEFORE INSERT` trigger that does `RAISE(ABORT, ...)`, and set `PROPAGATE_EXCEPTIONS` to False.
