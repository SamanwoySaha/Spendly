# Spec 02: User Registration

| Field | Value |
| --- | --- |
| Status | Draft |
| Size | Full |
| Branch | `feature/registration` |
| Created | 2026-12-24 |
| Stack | Flask 3.1.3, SQLite (`sqlite3`, no ORM), Jinja2 templates, vanilla JS |

## 1. Overview

`GET /register` already renders a sign-up form, but submitting it returns 405 because the route accepts only GET. This feature makes the form create an account: the server validates the input, stores the user with a hashed password, logs them in, and redirects them to `/profile`.

It is the first feature that writes user data from the browser and the first that uses a session. Logout (Step 3), the profile page (Step 4) and the expense pages (Steps 7 to 9) all need accounts and a logged-in user.

## 2. Goals and non-goals

**Goals**

- A visitor can create an account with name, email and password.
- The new user is logged in immediately (`session["user_id"]` is set).
- Invalid input and already-registered emails show a message on the form and create nothing.
- Passwords are stored only as werkzeug hashes.

**Non-goals**

- Signing in with an existing account (`POST /login`). It still returns 405 after this feature.
- Logout. `GET /logout` stays a stub (Step 3).
- A real profile page. `GET /profile` stays a stub (Step 4).
- Changing the navigation bar for logged-in users. It keeps showing "Sign in" and "Get started".
- CSRF protection. Deferred to the step that implements login (see section 15).
- Email verification, password reset, password confirmation field, rate limiting.

## 3. Dependencies

- **Requires:** Spec 01, database setup (`.claude/specs/01-database-setup.md`). Complete.
- **Affects:** `GET /register` page; all pages load the changed `static/js/main.js`; the app now sets a session cookie.
- **Blockers:** None.

## 4. Current state

- `app.py` — `register()` handles GET only and renders `register.html`. No `SECRET_KEY` is set, so writing to `session` raises `RuntimeError`.
- `database/db.py` — has `get_db()`, `init_db()`, `seed_db()`. No function creates a user. `users.email` is `UNIQUE` and case-sensitive.
- `templates/register.html` — form with `name`, `email`, `password` fields and an `{% if error %}` block using `.auth-error`. The form has a hardcoded `action="/register"`, does not refill values, and shows "Min. 8 characters" without enforcing it.
- `static/css/style.css` — already styles `.auth-*`, `.form-group`, `.form-input`, `.btn-submit`.
- `static/js/main.js` — contains only a comment.
- No `tests/` folder exists.
- **Pattern to follow:** `seed_db()` in `database/db.py` for the insert, `generate_password_hash` and the `with closing(get_db()) as conn, conn:` block.

## 5. User stories

### US-1: Create an account

As a visitor, I want to sign up with my name, email and password, so that I can track my own expenses.

Acceptance criteria:

- **Given** an unused email and valid fields, **when** I submit the form, **then** one user row is created, I am logged in and I am redirected to `/profile`.
- **Given** a password of 7 characters, **when** I submit, **then** the form reappears with "Password must be at least 8 characters." and no row is created.

### US-2: Be told the email is taken

As a returning visitor, I want to be told that my email already has an account, so that I do not create a second one.

Acceptance criteria:

- **Given** an account for `demo@spendly.com`, **when** I submit `Demo@Spendly.com`, **then** I see "An account with this email already exists." and no row is created.

## 6. User flows

**Main flow**

1. The visitor clicks "Get started" in the navigation bar.
2. The system shows the form at `/register`.
3. The visitor fills in the fields and clicks "Create account". The button becomes disabled.
4. The system validates, creates the user, clears the session, stores `user_id` in it and redirects to `/profile`.

**Alternative and failure flows**

- At step 3, if a field is empty or the email has no `@`, the browser blocks submission.
- At step 4, if server validation fails, the form is re-rendered with status 400, one error message, and name and email refilled. The password field is empty.
- At step 4, if the email is taken, the same happens with status 409.

## 7. Functional requirements

| ID | Requirement | Priority | Story |
| --- | --- | --- | --- |
| FR-1 | `/register` must accept GET and POST | Must | US-1 |
| FR-2 | The system must validate all fields on the server using section 12 | Must | US-1 |
| FR-3 | The system must trim name and email and lowercase the email before validating and storing | Must | US-1, US-2 |
| FR-4 | The system must store the password only as a `generate_password_hash` result | Must | US-1 |
| FR-5 | On success the system must call `session.clear()`, set `session["user_id"]` to the new row's id and redirect (302) to `url_for('profile')` | Must | US-1 |
| FR-6 | A duplicate email must be rejected with status 409 without creating a row, including when two requests arrive together | Must | US-2 |
| FR-7 | On any error the form must keep name and email and never echo the password | Must | US-1 |
| FR-8 | The app must read `SECRET_KEY` from the environment, and if it is unset use a random key and log a warning | Must | US-1 |
| FR-9 | The submit button must be disabled after the first submission | Should | US-1 |

## 8. Business rules

- **BR-1:** One account per email, compared after trimming and lowercasing.
- **BR-2:** Passwords are 8 to 128 characters and are not trimmed or altered.
- **BR-3:** The 8-character minimum applies to registration only. The seeded demo password `demo123` has 7 characters and must keep working once login exists.
- **BR-4:** `created_at` comes from the column default, which is UTC.
- **BR-5:** A successful registration replaces any session already in the browser. Logged-in users can still open `/register`.

Status changes: not applicable — users have no status.

## 9. Access control

| Action | Visitor | Logged-in user | Record owner | Admin |
| --- | --- | --- | --- | --- |
| View the form | Yes | Yes | Not applicable | No admin role exists |
| Create an account | Yes | Yes (switches the session) | Not applicable | No admin role exists |

- **Enforced in:** no restriction is needed; the route in `app.py` is public.
- **Visitor without access:** not applicable.
- **User without permission:** not applicable.

## 10. Routes and API

| Method | Path | Purpose | Access | Returns |
| --- | --- | --- | --- | --- |
| `GET` | `/register` | Show the form (existing) | Public | HTML page |
| `POST` | `/register` | Create the account (new method) | Public | Redirect or HTML page |

### `POST /register`

- **Input:** form fields `name`, `email`, `password`, all strings. A missing field is treated as an empty string (`request.form.get(field, "")`).
- **Success:** 302 to `/profile` with a session cookie.
- **Errors:**

| Status | Cause | Response |
| --- | --- | --- |
| 400 | A field fails section 12 | `register.html` with that field's message |
| 409 | Email already registered | `register.html` with "An account with this email already exists." |
| 500 | Database failure, for example a locked or unwritable file | Flask's default error page; the error is logged |

## 11. Database changes

No database changes. The existing `users` table (`id`, `name`, `email`, `password_hash`, `created_at`) is enough.

- **Relationships:** unchanged.
- **Indexes:** the `UNIQUE` constraint on `email` already provides one.
- **Migration:** none.
- **Existing rows:** not affected. A row whose email was inserted by hand with capital letters would not be matched by BR-1.
- **Undo:** not applicable.

**New helper in `database/db.py`:** `create_user(name, email, password)` hashes the password, inserts one row with `?` placeholders and returns the new id. It returns `None` when the insert raises `sqlite3.IntegrityError` for a duplicate email. Do not check for the email first and then insert; the constraint is the check.

## 12. Validation

Check in this order and show only the first failure.

| Field | Required | Rules | Error message |
| --- | --- | --- | --- |
| `name` | Yes | Trimmed; not empty | "Enter your name." |
| `name` | Yes | At most 100 characters | "Name must be 100 characters or fewer." |
| `email` | Yes | Trimmed, lowercased; at most 254 characters; matches `^[^@\s]+@[^@\s]+\.[^@\s]+$` | "Enter a valid email address." |
| `password` | Yes | At least 8 characters | "Password must be at least 8 characters." |
| `password` | Yes | At most 128 characters | "Password must be 128 characters or fewer." |

Put the validation in a helper function in `app.py`, so the route stays short. Browser attributes are only a convenience.

## 13. User interface

**Pages, templates and components**

- **Create:** none.
- **Modify:** `templates/register.html`:
  - `action="{{ url_for('register') }}"`
  - `value="{{ name }}"` and `value="{{ email }}"` (empty on GET)
  - `maxlength` 100 on name, 254 on email, 128 on password; `minlength="8"` on password
  - `autocomplete="name"`, `"email"`, `"new-password"`
  - `data-single-submit` on the `<form>`
  - on the error box, `id="register-error"` and `role="alert"`
  - on the failing field, `aria-invalid="true"` and `aria-describedby="register-error"` (the route passes `error_field`)
- **Modify:** `static/js/main.js` — for each `form[data-single-submit]`, disable its submit button on `submit`, and re-enable it on `pageshow` so the back button does not leave it disabled.

**Screen states**

| Screen | Loading | Empty | Error | Success |
| --- | --- | --- | --- | --- |
| Register | Button disabled, browser's own page loading | Blank fields | `.auth-error` box above the form | Redirect to `/profile` |

- **Entry point:** existing links to `url_for('register')` in `base.html`, `login.html` and `landing.html`.
- **Text:** headings and button labels are unchanged. Error messages are in sections 10 and 12.
- **Small screens:** unchanged; `.auth-container` is fluid up to `--auth-width`.

**Accessibility**

- Every input keeps its visible label, and the error is linked to its field.
- Everything works with the keyboard, with the existing focus border.
- The error is text, not only colour.

No CSS changes are needed.

## 14. Errors and edge cases

| ID | Situation | Expected behaviour |
| --- | --- | --- |
| EC-1 | Double click on "Create account" | The button is disabled after the first click, so one request is sent |
| EC-2 | Two requests with the same email at once | One succeeds; the other gets 409 |
| EC-3 | JavaScript off and double submit | The second response may say the email exists although the account was created. Accepted |
| EC-4 | Name or email of only spaces | Treated as empty; 400 |
| EC-5 | Unicode name, for example "प्रिया शर्मा" | Stored and displayed unchanged |
| EC-6 | HTML in the name, for example `<b>x</b>` | Stored as typed; Jinja2 escapes it in the refilled form |
| EC-7 | Back button after success | The form shows again; submitting the same email gives 409 |
| EC-8 | Server restarts with no `SECRET_KEY` set | Existing sessions become invalid. With `debug=True`, code reloads do this too |
| EC-9 | User closes the browser after registering | The session cookie expires and they cannot sign back in until login is built |

## 15. Security and privacy

- **Main risks:** bulk fake sign-ups and email enumeration (the 409 message confirms that an address is registered). Both are accepted for this step.
- **Ownership checks:** not applicable — no existing record is read or changed.
- **Injection and output:** `?` placeholders only; keep Jinja2 autoescaping, no `|safe`.
- **Request forgery:** no CSRF token in this step. Another site could submit this form and log a visitor into an account that site controls. Set `SESSION_COOKIE_SAMESITE="Lax"`, which limits use of the cookie on cross-site requests but does not close this gap. Add CSRF protection with login, before real expense data can be entered.
- **Session:** signed cookie holding only `user_id`; `session.clear()` before setting it; `HttpOnly` stays at Flask's default (on); not marked permanent. `Secure` is not set because the app runs on plain HTTP locally.
- **Rate limits:** none.
- **Personal data:** name, email and password hash, kept until the row is deleted. No in-app deletion exists.
- **Never log:** passwords, password hashes, the `SECRET_KEY`, the request form.

## 16. Performance

- **Expected volume:** a local app with few users. Each sign-up runs one `INSERT` and one password hash.
- **Pagination:** not applicable — no lists.
- **Queries to watch:** none.
- **Caching:** None.

## 17. Outside services and background work

Not applicable — no outside services or background jobs.

## 18. Configuration and packages

- **Environment variables:** `SECRET_KEY` — signs the session cookie. Optional for local development, required anywhere else. Generate with `python -c "import secrets; print(secrets.token_hex(32))"` and `export` it in the shell. The app does not load `.env` files itself.
- **New packages:** No new dependencies (`secrets` and `os` are standard library).

## 19. Logging and monitoring

- **Log:** `app.logger.info` with the new user id on success; `app.logger.warning` once at startup if `SECRET_KEY` is unset.
- **Watch after release:** not applicable — there is no deployment or monitoring setup.

## 20. Files

**Change**

| File | Change |
| --- | --- |
| `app.py` | `SECRET_KEY` and cookie config; GET and POST on `/register`; validation helper; import `create_user` |
| `database/db.py` | Add `create_user()` |
| `templates/register.html` | See section 13 |
| `static/js/main.js` | Single-submit handling |
| `CLAUDE.md` | Add `POST /register` to the route table |

**Create**

| File | Purpose |
| --- | --- |
| `tests/__init__.py` | Lets plain `pytest` import `app` and `database` from the project root |
| `tests/conftest.py` | App and client fixtures on a temporary database |
| `tests/test_registration.py` | Tests from section 23 |

## 21. Rules for implementation

- New routes go in `app.py`; no blueprints. All SQL goes in `database/db.py`.
- No SQLAlchemy or other ORM. Parameterised queries only.
- Hash passwords with `werkzeug.security.generate_password_hash`.
- Templates extend `base.html` and use `url_for()` for internal links.
- Use existing classes and CSS variables; no inline styles, no new hex values.
- Vanilla JS only.
- Keep port 5001. Do not implement any stub route.
- Do not change behaviour outside this spec.
- Do not add packages.
- Verify test results with a subagent, as `CLAUDE.md` requires.

## 22. Implementation order

1. Add `create_user()` — check: calling it twice with one email returns an id, then `None`.
2. Add `SECRET_KEY` and cookie config — check: the app starts and `GET /register` still works.
3. Add the POST handling and validation — check: a valid sign-up lands on the `/profile` placeholder.
4. Update `register.html` — check: errors keep name and email.
5. Update `main.js` — check: the button disables on submit and works again after going back.
6. Add tests and update `CLAUDE.md` — check: `pytest` passes.

## 23. Test plan

| ID | Type | Scenario | Expected result | Covers |
| --- | --- | --- | --- | --- |
| T-1 | Integration | GET `/register` | 200 with the form | FR-1 |
| T-2 | Integration | Valid POST | 302 to `/profile`; one new row; session `user_id` matches it | FR-1, FR-5 |
| T-3 | Integration | Stored password | Differs from input; `check_password_hash` is true | FR-4 |
| T-4 | Integration | `"  New@Example.COM "` as email | Stored as `new@example.com` | FR-3 |
| T-5 | Integration | Each invalid row in section 12, and missing fields | 400, exact message, no new row | FR-2 |
| T-6 | Integration | `DEMO@spendly.com` | 409, exact message, no new row | FR-6 |
| T-7 | Unit | `create_user` twice with one email | Second returns `None` | FR-6 |
| T-8 | Integration | Failed POST | Name and email refilled; password absent from the HTML | FR-7 |
| T-9 | Integration | Import the app with `SECRET_KEY` set and unset | Set value is used; otherwise a non-empty key and a warning | FR-8 |
| T-10 | Manual | Double click, then back button | One request; button usable again | FR-9 |

- **Test data:** set `database.db.DB_PATH` to a file under `tmp_path` **before** importing `app`, because importing it creates and seeds the database. Then call `init_db()` and `seed_db()` in each test's fixture, since the import runs only once. Tests must never touch `expense_tracker.db`.
- **Command:** `pytest`

## 24. Release and rollback

- **Release:** no migration. Set `SECRET_KEY` anywhere other than local development, then deploy.
- **Rollback:** revert the feature commits. Accounts already created stay in the database and are harmless.

## 25. Assumptions and open questions

**Confirmed by the user:** log in automatically after sign-up; say that the email already exists; defer CSRF protection.

**Assumptions**

- **A-1:** Success redirects to `/profile`, which shows only placeholder text until Step 4. If that is unwanted, redirect to `/` instead.
- **A-2:** An unset `SECRET_KEY` falls back to a random key so `python app.py` still works. If the app should refuse to start, change FR-8.
- **A-3:** Emails are stored lowercased.
- **A-4:** Limits are name 100, email 254, password 8 to 128 characters.
- **A-5:** Logged-in users are not redirected away from `/register`, because there is no logout yet.

**Open questions**

- **Q-1:** Which step implements `POST /login`? `CLAUDE.md` lists Step 3 as logout only. Project owner decides; does not block this work, but CSRF protection and signing back in depend on it.
- **Q-2:** Should `templates/privacy.html` mention the session cookie? Project owner decides; does not block.

## 26. Definition of done

- [ ] Submitting valid details on `/register` lands on `/profile` and adds one row to `users`
- [ ] The stored `password_hash` is not the plain password
- [ ] A 7-character password shows "Password must be at least 8 characters." (test by removing `minlength` in dev tools, or with `pytest`)
- [ ] Registering `Demo@Spendly.com` shows "An account with this email already exists."
- [ ] After an error, name and email are still filled in and password is empty
- [ ] All tests pass with `pytest`, and `expense_tracker.db` is unchanged by them
- [ ] `/`, `/login`, `/terms` and `/privacy` still load
