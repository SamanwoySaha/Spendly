---
name: testing-notes
description: Reusable test helpers, how to fix "today", parse HTML, and pitfalls with CSRF, forms and failed writes in Spendly tests
metadata:
  type: project
---

- `tests/test_profile.py` has importable helpers (`login`, `register`, `add_expenses`, `rows_of`, `stats_of`, `categories_of`, `shown`).
- `tests/test_profile_filter.py` has a `Page` HTML parser (stdlib) for attributes, labels and ARIA, and a `set_today` fixture that patches `app.date` to fix `date.today()` for route tests.
- `Page.field()` finds only `<input>`; `tests/test_add_expense.py` has `field_of` (input or select), `options_of`, `flashes` and `token_from`.
- CSRF tests: log in or register before setting `CSRF_ENABLED` to True, or the helper fails silently. The logged-in layout may hold a second `csrf_token` (logout form), so scope lookups to the form.
- A real failed insert without mocking: create a `BEFORE INSERT` trigger that does `RAISE(ABORT, ...)`, and set `PROPAGATE_EXCEPTIONS` to False.
