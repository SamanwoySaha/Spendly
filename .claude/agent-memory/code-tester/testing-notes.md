---
name: testing-notes
description: Reusable test helpers and how to fix "today" or parse HTML in Spendly tests
metadata:
  type: project
---

- `tests/test_profile.py` has importable helpers (`login`, `register`, `add_expenses`, `rows_of`, `stats_of`, `categories_of`, `shown`).
- `tests/test_profile_filter.py` has a `Page` HTML parser (stdlib) for attributes, labels and ARIA, and a `set_today` fixture that patches `app.date` to fix `date.today()` for route tests.
