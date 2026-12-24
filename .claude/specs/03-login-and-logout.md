# Spec 03: Login and Logout

| Field | Value |
| --- | --- |
| Status | Draft |
| Size | Full |
| Branch | `feature/login-and-logout` |
| Created | 2026-12-24 |
| Stack | Flask 3.1.3, SQLite (`sqlite3`, no ORM), Jinja2 templates, vanilla JS |

## 1. Overview

Registration (spec 02) creates an account and signs the user in, but there is no way to sign back in or out. `GET /login` shows a form that posts to `/login`, which returns 405, and `GET /logout` is a placeholder string.

This feature lets a user with an account sign in and sign out, shows the right navigation links for each state, and requires sign-in for `/profile`. It also adds the CSRF protection that spec 02 deferred to this step, and limits repeated failed sign-ins.

## 2. Goals and non-goals

**Goals**

- A registered user, including `demo@spendly.com`, can sign in with email and password.
- A signed-in user can sign out from the navigation bar.
- The navigation bar shows "Sign out" when signed in, and "Sign in" and "Get started" when not.
- `/profile` is reachable only when signed in.
- Every POST request (`/register`, `/login`, `/logout`) requires a valid CSRF token.
- Five failed sign-ins for one email from one IP address in 15 minutes block further attempts.

**Non-goals**

- A real profile page. `/profile` keeps its placeholder text until Step 4, so it has no navigation bar and no "Sign out" button.
- Guarding `/expenses/...` routes. Steps 7 to 9 apply the decorator added here.
- "Remember me", password reset, password change, email verification.
- Returning to the originally requested page after sign-in (no `next` parameter, so no open redirect).
- A "You have signed out" message. The project has no flash message area.
- Revoking sessions on the server (see section 15).
- Changing the "Create free account" links on the landing page, or the hardcoded footer links in `base.html`.

## 3. Dependencies

- **Requires:** spec 01 (database setup) and spec 02 (registration). Both are merged into `main`.
- **Affects:** `POST /register` now needs a CSRF token; signed-in users can no longer open `/register` (this replaces spec 02 BR-5 and A-5); the navigation bar on every page that extends `base.html`; `/profile` now needs sign-in; existing registration tests run with CSRF turned off.
- **Blockers:** None.

## 4. Current state

- `app.py` — sets `SECRET_KEY` and `SESSION_COOKIE_SAMESITE="Lax"`. `register()` calls `session.clear()` and sets `session["user_id"]` on success. `login()` accepts GET only. `logout()` and `profile()` return plain strings. Nothing reads `session["user_id"]`.
- `database/db.py` — has `get_db()`, `init_db()`, `create_user()`, `seed_db()`. No function reads a user or checks a password.
- `templates/base.html` — the navigation bar always shows "Sign in" and "Get started".
- `templates/login.html` — form with `email` and `password` and an `{% if error %}` block. It has a hardcoded `action="/login"`, does not refill the email and has no `autocomplete`.
- `templates/register.html` — form with `data-single-submit` and linked error markup.
- `static/js/main.js` — disables the submit button of `form[data-single-submit]`. It finds the button with `[type="submit"]`.
- `static/css/style.css` — styles `.nav-links`, `.nav-cta` and `.auth-*`. At 600px and below it hides `.nav-links a:not(.nav-cta)`.
- `tests/conftest.py`, `tests/test_registration.py` — temporary database fixture; registration tests post without a token, and one asserts that the session after sign-up is exactly `{"user_id": ...}`.
- **Pattern to follow:** `register()` in `app.py` and `templates/register.html`.

## 5. User stories

### US-1: Sign in

As a registered user, I want to sign in with my email and password, so that I can get back to my expenses.

Acceptance criteria:

- **Given** the demo account, **when** I submit `demo@spendly.com` and `demo123`, **then** I am redirected to `/profile` and my session holds my user id.
- **Given** a wrong password or an unknown email, **when** I submit, **then** the form reappears with "Invalid email or password." and I am not signed in.

### US-2: Sign out

As a signed-in user, I want to sign out, so that the next person using this browser cannot see my account.

Acceptance criteria:

- **Given** I am signed in, **when** I click "Sign out", **then** my session is emptied, I land on `/` and the navigation bar shows "Sign in".
- **Given** I am signed in, **when** a request to `POST /logout` arrives without a valid token, **then** it gets 400 and I stay signed in.

### US-3: Private pages

As a user, I want my pages to require sign-in, so that visitors cannot open them.

Acceptance criteria:

- **Given** I am signed in, **when** I open `/profile`, **then** I see the placeholder page.
- **Given** I am not signed in, **when** I open `/profile`, **then** I am redirected to `/login`.

### US-4: Resist password guessing

As a user, I want repeated wrong passwords to be blocked, so that my account is harder to break into.

Acceptance criteria:

- **Given** 4 failed attempts, **when** I enter the correct password, **then** I am signed in and the count is reset.
- **Given** 5 failed attempts in 15 minutes, **when** I try again, even with the correct password, **then** I get "Too many sign-in attempts. Wait 15 minutes and try again."

## 6. User flows

**Main flow: sign in**

1. The visitor clicks "Sign in" in the navigation bar.
2. The system shows the form at `/login` with a hidden CSRF token.
3. The visitor enters email and password and clicks "Sign in". The button becomes disabled.
4. The system checks the token, the fields, the attempt limit and the password.
5. The system clears the session, stores `user_id` and redirects to `/profile`.

**Main flow: sign out**

1. On a page with the navigation bar, the user clicks "Sign out".
2. The system checks the token, clears the session and redirects to `/`.

**Alternative and failure flows**

- At sign-in step 3, if a field is empty or the email has no `@`, the browser blocks submission.
- At sign-in step 4, a bad token gives 400; an empty field gives 400; an exhausted limit gives 429; wrong credentials give 401. Except for a bad token, the form reappears with one message and the email refilled.
- A signed-in user who opens `/login` or `/register` is redirected to `/profile`.

## 7. Functional requirements

| ID | Requirement | Priority | Story |
| --- | --- | --- | --- |
| FR-1 | `/login` must accept GET and POST | Must | US-1 |
| FR-2 | On correct credentials the system must call `session.clear()`, set `session["user_id"]` and redirect (302) to `url_for('profile')` | Must | US-1 |
| FR-3 | The system must trim and lowercase the email, and use the password unaltered | Must | US-1 |
| FR-4 | An unknown email and a wrong password must give the same status (401) and message | Must | US-1 |
| FR-5 | On any sign-in error the form must keep the email and never echo the password | Must | US-1 |
| FR-6 | `POST /logout` must call `session.clear()` and redirect (302) to `url_for('landing')`; `GET /logout` must return 405 | Must | US-2 |
| FR-7 | With `CSRF_ENABLED` true, every POST to an existing route must be rejected with 400 unless the form's `csrf_token` matches the session's, except as in BR-6 | Must | US-1, US-2 |
| FR-8 | Each request except static files must load the signed-in user into `g.user`, and must clear a session whose user no longer exists | Must | US-3 |
| FR-9 | A `login_required` decorator must redirect (302) visitors to `url_for('login')`, and must protect `/profile` | Must | US-3 |
| FR-10 | Responses from `login_required` views must send `Cache-Control: no-store` | Should | US-2, US-3 |
| FR-11 | The navigation bar must reflect the signed-in state | Must | US-2 |
| FR-12 | Signed-in requests to `/login` and `/register` (GET or POST) must redirect (302) to `url_for('profile')` | Should | US-1 |
| FR-13 | The system must enforce the attempt limit in BR-4 and BR-5 | Must | US-4 |
| FR-14 | The sign-in and sign-out buttons must be disabled after the first click | Should | US-1, US-2 |

## 8. Business rules

- **BR-1:** Email is compared after trimming and lowercasing, as at registration.
- **BR-2:** There is no minimum password length at sign-in (`demo123` has 7 characters). Do not reuse `validate_registration`.
- **BR-3:** An email over 254 characters or a password over 128 characters is treated as wrong credentials, without a database query or password hash. It counts as an attempt.
- **BR-4:** The limit key is `(normalised email, request.remote_addr)`. At most 5 failed attempts are allowed per key in any 900 seconds, measured with `time.monotonic()`. Requests with empty fields or a bad token do not count.
- **BR-5:** While holding a `threading.Lock`: drop timestamps older than 900 seconds (and empty keys), return 429 if the key has 5, otherwise append the current time. Then check the password. On success, delete the key. Blocked requests add nothing, so the block ends 900 seconds after the first of the 5 failures. The counter lives in a module-level dict in `app.py` named `login_attempts`.
- **BR-6:** `POST /logout` from a browser that is not signed in skips the token check and redirects to `/`. There is nothing to protect, and this avoids a 400 when signing out from a second tab.
- **BR-7:** Sessions are not permanent; the cookie ends when the browser session ends, as today.

Status changes: not applicable — users have no status.

## 9. Access control

| Action | Visitor | Logged-in user | Record owner | Admin |
| --- | --- | --- | --- | --- |
| View or submit `/login` | Yes | Redirected to `/profile` | Not applicable | No admin role exists |
| View or submit `/register` | Yes | Redirected to `/profile` | Not applicable | No admin role exists |
| `POST /logout` | Redirected to `/` | Yes | Not applicable | No admin role exists |
| View `/profile` | No | Yes | Not applicable (no per-user data yet) | No admin role exists |

- **Enforced in:** `login_required` and the `before_request` functions in `app.py`.
- **Visitor without access:** 302 to `/login`.
- **User without permission:** not applicable — no records are shown or changed.

## 10. Routes and API

| Method | Path | Purpose | Access | Returns |
| --- | --- | --- | --- | --- |
| `GET` | `/login` | Show the form (existing) | Public | Page, or redirect if signed in |
| `POST` | `/login` | Sign in (new method) | Public | Redirect or page |
| `POST` | `/logout` | Sign out (replaces the `GET` stub) | Public | Redirect |
| `GET`, `POST` | `/register` | Existing; adds token check and signed-in redirect | Public | Page or redirect |
| `GET` | `/profile` | Existing stub; adds sign-in requirement | Signed in | Placeholder text or redirect |

### `POST /login`

- **Input:** form fields `email`, `password`, `csrf_token`, all strings. A missing field is an empty string.
- **Success:** 302 to `/profile` with a new session.
- **Errors**, checked in this order:

| Status | Cause | Response |
| --- | --- | --- |
| 400 | Missing or wrong token | `abort(400, description="Your form expired. Go back, reload the page and try again.")` |
| 400 | Email or password empty | `login.html`, "Enter your email and password." |
| 429 | Attempt limit reached | `login.html`, "Too many sign-in attempts. Wait 15 minutes and try again." |
| 401 | Unknown email or wrong password | `login.html`, "Invalid email or password." |
| 500 | Database failure | Flask's default error page; the error is logged |

### `POST /logout`

- **Input:** form field `csrf_token`.
- **Success:** 302 to `/` with an emptied session.
- **Errors:** 400 (same `abort` as above) if signed in and the token is missing or wrong; 405 for `GET`.

### `POST /register`

- Unchanged from spec 02, plus the `csrf_token` field, the 400 `abort` above and the signed-in redirect.

### `GET /login` and `GET /profile`

- **Input:** none.
- **Errors:** none of their own; the redirects in section 9 apply.

## 11. Database changes

No database changes. The `users` table (`id`, `name`, `email`, `password_hash`, `created_at`) is enough. There is no migration, backfill or undo step.

**New helpers in `database/db.py`** (parameterised queries, `with closing(get_db()) as conn`):

- `authenticate_user(email, password)` — returns the user's `id` if the password matches `password_hash` (`check_password_hash`), otherwise `None`. For an unknown email it must still run `check_password_hash` against a dummy hash created once at module level, so both cases take similar time.
- `get_user_by_id(user_id)` — returns a row with `id`, `name`, `email` (not `password_hash`), or `None`.

## 12. Validation

| Field | Required | Rules | Error message |
| --- | --- | --- | --- |
| `email` | Yes | Trimmed and lowercased; not empty | "Enter your email and password." |
| `password` | Yes | Not empty; never trimmed | "Enter your email and password." |
| `email`, `password` | — | At most 254 and 128 characters (BR-3) | "Invalid email or password." |
| `csrf_token` | Yes, when CSRF is enabled | Equals `session["csrf_token"]` | "Your form expired. Go back, reload the page and try again." |

There is no email format check at sign-in. Validate on the server; browser attributes are only a convenience.

## 13. User interface

**Pages, templates and components**

- **Create:** none.
- **Modify:** `templates/login.html`:
  - `action="{{ url_for('login') }}"` and `data-single-submit`
  - hidden `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">`
  - `value="{{ email }}"` (empty on GET), `maxlength="254"`, `autocomplete="email"`
  - password: `maxlength="128"` (matches registration, which truncates longer pasted text the same way), `autocomplete="current-password"`
  - error box gets `id="login-error"` and `role="alert"`
  - on any error both inputs get `aria-describedby="login-error"`; `aria-invalid="true"` goes on the empty fields (400) or both fields (401), and on neither for 429
- **Modify:** `templates/register.html` — add the hidden token input.
- **Modify:** `templates/base.html` — inside `.nav-links`, `{% if g.user %}` show:

  ```html
  <form method="POST" action="{{ url_for('logout') }}" data-single-submit>
      <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
      <button type="submit" class="nav-cta nav-logout">Sign out</button>
  </form>
  ```

  Otherwise show the two existing links. `type="submit"` is required, or `main.js` cannot find the button.
- **Modify:** `static/css/style.css` — add `.nav-logout` in the Navbar section: `border: none; font: inherit; cursor: pointer;`. Colours and padding come from `.nav-cta`.

**Screen states**

| Screen | Loading | Empty | Error | Success |
| --- | --- | --- | --- | --- |
| Sign in | Button disabled | Blank fields | `.auth-error` above the form | Redirect to `/profile` |
| Sign out | Button disabled | Not applicable | Plain 400 page | Redirect to `/` |

- **Entry point:** the existing "Sign in" links in `base.html` and `register.html`; the new "Sign out" button.
- **Text:** login headings and the "Sign in" button are unchanged. Messages are in section 10.
- **Small screens:** "Sign out" is a button, so the 600px rule that hides plain links does not hide it.

**Accessibility**

- Every input keeps its visible label, and errors are linked to the fields as above.
- "Sign out" is a real button, reachable and usable by keyboard with a visible focus. Do not remove its outline.
- Errors are text, not only colour.

## 14. Errors and edge cases

| ID | Situation | Expected behaviour |
| --- | --- | --- |
| EC-1 | Double click on "Sign in" or "Sign out" | One request is sent |
| EC-2 | Parallel wrong-password requests | No more than 5 passwords are checked per key (BR-5) |
| EC-3 | Server restarts or debug reload | Attempt counts reset. Without `SECRET_KEY`, sessions also end |
| EC-4 | Old form submitted after the session changed (back button, sign-out elsewhere) | 400 with the "form expired" text; reloading fixes it. `POST /logout` when already signed out redirects (BR-6) |
| EC-5 | Session points to a deleted user | Session cleared; treated as a visitor |
| EC-6 | Back button after sign-out | `/profile` is not served from cache; the redirect to `/login` happens |
| EC-7 | Non-ASCII or very long `csrf_token` | 400, not 500: compare UTF-8 bytes with `hmac.compare_digest` |
| EC-8 | No token in the session yet | Any submitted token, including empty, is rejected |
| EC-9 | POST to an unknown URL or a GET-only route | Still 404 or 405: skip the check when `request.endpoint` is `None` |
| EC-10 | User row inserted by hand with capitals in the email | Cannot sign in (BR-1). Accepted |

## 15. Security and privacy

- **Main risks:** password guessing, cross-site requests, session fixation, account enumeration.
- **Guessing:** limited per email and IP (BR-4). Trying one password across many emails, or using many IPs, is not limited. Accepted for a local app.
- **Enumeration:** sign-in does not reveal whether an email exists. Registration still does (accepted in spec 02).
- **Ownership checks:** not applicable — the only user data read is the signed-in user's own row.
- **Injection and output:** `?` placeholders only; Jinja2 autoescaping, no `|safe`.
- **Request forgery:** a random token (`secrets.token_hex(32)`) in the session, created on first use by the `csrf_token()` template global and checked on every POST. `session.clear()` at sign-in and sign-out discards it. Sign-out is POST only.
- **Session:** signed cookie holding `user_id` and, after a form is rendered, `csrf_token`. `HttpOnly` and `SameSite=Lax` stay; `Secure` is not set because the app runs on plain HTTP locally. Because the cookie is the whole session, a copy taken before sign-out keeps working until `SECRET_KEY` changes.
- **Rate limits:** sign-in only, as above. Registration and sign-out are not limited.
- **Personal data:** nothing new is stored. Email and IP are held in memory for at most 15 minutes, until the next sign-in attempt prunes them.
- **Never log:** passwords, hashes, CSRF tokens, `SECRET_KEY`, the request form, submitted emails.

## 16. Performance

- **Expected volume:** a local app with few users.
- **Pagination:** not applicable — no lists.
- **Queries to watch:** one primary-key lookup per signed-in request; one lookup on the unique `email` index plus one password hash check per sign-in attempt.
- **Caching:** None.

## 17. Outside services and background work

Not applicable — no outside services or background jobs.

## 18. Configuration and packages

- **Environment variables:** no new ones. `SECRET_KEY` works as in spec 02.
- **App config:** `CSRF_ENABLED`, set to `True` in `app.py`. Only tests set it to `False`. It is not read from the environment.
- **New packages:** No new dependencies (`hmac`, `threading`, `time`, `functools`, `secrets` are standard library).

## 19. Logging and monitoring

- **Log:** `app.logger.info` "Logged in user id=%s" and "Logged out user id=%s"; `app.logger.warning` for a failed sign-in and for a blocked one, with the IP address only.
- **Watch after release:** not applicable — there is no deployment or monitoring setup.

## 20. Files

**Change**

| File | Change |
| --- | --- |
| `app.py` | User loading, CSRF, `login_required`, attempt limit, `POST /login`, `POST /logout`, signed-in redirects, guard on `/profile` |
| `database/db.py` | Add `authenticate_user()` and `get_user_by_id()` |
| `templates/base.html` | Navigation by signed-in state |
| `templates/login.html` | See section 13 |
| `templates/register.html` | Token input |
| `static/css/style.css` | `.nav-logout` |
| `tests/conftest.py` | Set `CSRF_ENABLED` to `False`; clear `login_attempts` for each test |
| `CLAUDE.md` | Route table: add `POST /login`; replace `GET /logout` stub with `POST /logout`, implemented; note `/profile` needs sign-in |

**Create**

| File | Purpose |
| --- | --- |
| `tests/test_auth.py` | Tests from section 23 |

## 21. Rules for implementation

- New routes go in `app.py`; no blueprints or new modules. All SQL and password checks go in `database/db.py`.
- No SQLAlchemy or other ORM. Parameterised queries only.
- Passwords are checked with `werkzeug.security.check_password_hash`.
- Register `load_user` before the CSRF check, because BR-6 needs `g.user`. Keep the routes short by putting logic in helpers.
- Put `@app.route` above `@login_required`, and use `functools.wraps`.
- Use `abort()` for HTTP errors. The form errors in section 10 re-render the template with a status code.
- Templates extend `base.html` and use `url_for()` for internal links.
- Use existing CSS classes and variables; no inline styles, no new hex values.
- Keep port 5001. `/profile` keeps its placeholder string; do not implement any stub page.
- Do not add packages. Do not change behaviour outside this spec.
- Verify test results with a subagent, as `CLAUDE.md` requires.

## 22. Implementation order

1. Add the two database helpers — check: the demo credentials return an id; a wrong password returns `None`.
2. Add `CSRF_ENABLED`, the token global and the check; add the input to `register.html`; update `conftest.py` — check: `pytest` passes and registering in the browser works.
3. Add `load_user`, `POST /login`, the signed-in redirects and the `login.html` changes — check: the demo user can sign in.
4. Add `POST /logout`, the navigation changes and CSS — check: sign out from `/` works, including below 600px.
5. Add `login_required` on `/profile` — check: a private window is sent to `/login`.
6. Add the attempt limit — check: the sixth wrong attempt shows the 429 message.
7. Add `tests/test_auth.py` and update `CLAUDE.md` — check: `pytest` passes.

## 23. Test plan

| ID | Type | Scenario | Expected result | Covers |
| --- | --- | --- | --- | --- |
| T-1 | Integration | GET `/login`; POST demo credentials, email as `"  DEMO@Spendly.com "` | 200 with form; then 302 to `/profile`, session `user_id` is the demo user's, stale keys gone | FR-1, FR-2, FR-3 |
| T-2 | Integration | Wrong password, unknown email, password with an added space, over-long input | 401, same message, no `user_id` | FR-3, FR-4 |
| T-3 | Integration | Empty or missing fields | 400, "Enter your email and password." | FR-5 |
| T-4 | Integration | Failed sign-in | Email refilled and escaped; password absent | FR-5 |
| T-5 | Integration | POST `/logout` signed in; GET `/logout` | 302 to `/` with empty session; 405 | FR-6 |
| T-6 | Integration | CSRF enabled: each POST route with no token, wrong token, non-ASCII token | 400; nothing changes | FR-7 |
| T-7 | Integration | CSRF enabled: token read from the rendered form, for register, login, logout | Succeeds | FR-7 |
| T-8 | Integration | CSRF enabled: POST `/logout` signed out; POST `/terms` | 302 to `/`; 405 | FR-7 |
| T-9 | Integration | Session with a non-existent `user_id` opens `/profile` | 302 to `/login`; `user_id` removed | FR-8 |
| T-10 | Integration | `/profile` as visitor and as user | 302 to `/login`; 200 with `no-store` | FR-9, FR-10 |
| T-11 | Integration | `/` as visitor and as user | "Get started" versus "Sign out" | FR-11 |
| T-12 | Integration | Signed-in GET and POST on `/login` and `/register` | 302 to `/profile`; no new user | FR-12 |
| T-13 | Integration | 5 failures then the correct password; another email; after 900 s with `time.monotonic` patched | 429; other email unaffected; then 302 | FR-13 |
| T-14 | Integration | 4 failures, success, sign out, 1 failure | 401, not 429 | FR-13 |
| T-15 | Manual | Double click both buttons; back after sign-out; view below 600px; use the keyboard | One request; redirect to `/login`; "Sign out" visible and focusable | FR-10, FR-14 |

- **Test data:** the seeded demo user from the `app` fixture in `tests/conftest.py`. CSRF tests set `CSRF_ENABLED` to `True` with `monkeypatch.setitem`. Tests must never touch `expense_tracker.db`.
- **Command:** `pytest`

## 24. Release and rollback

- **Release:** no migration. Set `SECRET_KEY` anywhere other than local development. Pages left open from before the release have no token and need a reload.
- **Rollback:** revert the feature commits. No data needs cleaning up.

## 25. Assumptions and open questions

**Confirmed by the user:** sign-out is a POST with a CSRF token; failed sign-ins are limited in memory (5 per email and IP in 15 minutes); `/profile` requires sign-in while staying a placeholder.

**Assumptions**

- **A-1:** Step 3 includes `POST /login`, although `CLAUDE.md` lists Step 3 as logout only. The requested feature is "login and logout", and this answers spec 02 Q-1.
- **A-2:** CSRF also covers `/register`, as spec 02 section 15 intends.
- **A-3:** Signed-in users are redirected from `/login` and `/register` to `/profile`. They switch accounts by signing out first.
- **A-4:** The signed-in navigation bar shows only "Sign out", not the user's name.
- **A-5:** Sign-out goes to the landing page.
- **A-6:** The app runs as one process with no proxy, so the in-memory limit and `request.remote_addr` are meaningful. Otherwise the limit needs shared storage and proxy configuration.
- **A-7:** Tests turn CSRF off by default, so the existing registration tests stay unchanged.

**Open questions**

- **Q-1:** Should `templates/privacy.html` mention the session cookie (carried over from spec 02)? Project owner decides; does not block.

## 26. Definition of done

- [ ] Signing in as `demo@spendly.com` / `demo123` lands on `/profile`
- [ ] A wrong password and an unknown email both show "Invalid email or password."
- [ ] The sixth attempt after 5 failures shows "Too many sign-in attempts. Wait 15 minutes and try again."
- [ ] When signed in, `/` shows "Sign out"; clicking it returns to `/` with "Sign in" and "Get started"
- [ ] Opening `/profile` when signed out redirects to `/login`
- [ ] Opening `/logout` in the address bar returns 405
- [ ] Posting any form without its CSRF token returns 400
- [ ] All tests pass with `pytest`, and `expense_tracker.db` is unchanged by them
- [ ] Registration still works, and `/`, `/terms` and `/privacy` still load
