import logging
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

import database.db
from database.db import authenticate_user, create_user, get_db, get_user_by_id

EMAIL = "demo@spendly.com"
PASSWORD = "demo123"
EMPTY = "Enter your email and password."
INVALID = "Invalid email or password."
BLOCKED = "Too many sign-in attempts. Wait 15 minutes and try again."
EXPIRED = "Your form expired."
NEW_USER = {"name": "Asha", "email": "asha@example.com", "password": "s3cret-pass"}


def login(client, email=EMAIL, password=PASSWORD, **kwargs):
    return client.post(
        "/login", data={"email": email, "password": password}, **kwargs
    )


def session_of(client):
    with client.session_transaction() as session:
        return dict(session)


def set_session(client, **values):
    with client.session_transaction() as session:
        session.update(values)


def token_from(response):
    return re.search(r'name="csrf_token" value="(\w+)"', response.text)[1]


def user_count():
    with closing(get_db()) as conn:
        return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]


def demo_id():
    return authenticate_user(EMAIL, PASSWORD)


@pytest.fixture
def csrf_on(app, monkeypatch):
    monkeypatch.setitem(app.config, "CSRF_ENABLED", True)


@pytest.fixture
def clock(monkeypatch):
    """A clock that only moves when the test changes clock["now"]."""
    state = {"now": 1000}
    monkeypatch.setattr("app.time.monotonic", lambda: state["now"])
    return state


# Database helpers

def test_authenticate_user(app):
    assert isinstance(demo_id(), int)
    assert authenticate_user(EMAIL, "wrong") is None
    assert authenticate_user("nobody@example.com", PASSWORD) is None


@pytest.mark.parametrize(
    "email, password, checks",
    [
        (EMAIL, "wrong", 1),
        ("nobody@example.com", PASSWORD, 1),
        ("a" * 255, PASSWORD, 0),
        (EMAIL, "p" * 129, 0),
    ],
)
def test_number_of_password_checks(app, monkeypatch, email, password, checks):
    calls = []
    monkeypatch.setattr(
        database.db, "check_password_hash", lambda *args: calls.append(args)
    )
    assert authenticate_user(email, password) is None
    assert len(calls) == checks


def test_get_user_by_id_omits_the_hash(app):
    user = dict(get_user_by_id(demo_id()))
    assert user.pop("created_at")
    assert user == {"id": demo_id(), "name": "Demo User", "email": EMAIL}
    assert get_user_by_id(9999) is None


# Login

def test_get_shows_form(client):
    response = client.get("/login")
    assert response.status_code == 200
    assert 'action="/login"' in response.text
    assert 'value="None"' not in response.text
    assert "aria-invalid" not in response.text
    assert "aria-describedby" not in response.text
    assert client.head("/login").status_code == 200


def test_login_sets_a_clean_session(client):
    set_session(client, stale="value")
    response = login(client, email="  DEMO@Spendly.com ")

    assert response.status_code == 302
    assert response.headers["Location"] == "/profile"
    assert session_of(client) == {"user_id": demo_id()}


@pytest.mark.parametrize(
    "email, password",
    [
        (EMAIL, "wrong"),
        ("nobody@example.com", PASSWORD),
        (EMAIL, PASSWORD + " "),
        ("a" * 243 + "@example.com", PASSWORD),
        (EMAIL, "p" * 129),
    ],
)
def test_wrong_credentials(client, email, password):
    response = login(client, email=email, password=password)

    assert response.status_code == 401
    assert INVALID in response.text
    assert response.text.count('aria-invalid="true"') == 2
    assert response.text.count('aria-describedby="login-error"') == 2
    assert "user_id" not in session_of(client)


@pytest.mark.parametrize(
    "data, invalid",
    [
        ({"email": "", "password": "x"}, 1),
        ({"email": "   ", "password": "x"}, 1),
        ({"password": "x"}, 1),
        ({"email": EMAIL, "password": ""}, 1),
        ({"email": EMAIL}, 1),
        ({}, 2),
    ],
)
def test_empty_fields(client, data, invalid):
    response = client.post("/login", data=data)

    assert response.status_code == 400
    assert EMPTY in response.text
    assert response.text.count('aria-invalid="true"') == invalid


def test_errors_keep_the_email_but_not_the_password(client):
    email = '"><b>x</b>@example.com'
    escaped = 'value="&#34;&gt;&lt;b&gt;x&lt;/b&gt;@example.com"'

    response = login(client, email=email, password="")
    assert response.status_code == 400
    assert escaped in response.text

    for status in [401] * 5 + [429]:
        response = login(client, email=email, password="zebra-quartz-91")
        assert response.status_code == status
        assert escaped in response.text
        assert "<b>x</b>" not in response.text
        assert "zebra-quartz-91" not in response.text


def test_logs_have_no_email_or_password(app, client, caplog):
    with caplog.at_level(logging.INFO, logger=app.logger.name):
        for _ in range(6):
            login(client, email="nobody@example.com", password="zebra-quartz-91")
        login(client)
        client.post("/logout")

    assert "Failed login attempt from 127.0.0.1" in caplog.text
    assert "Blocked login attempt from 127.0.0.1" in caplog.text
    assert f"Logged in user id={demo_id()}" in caplog.text
    assert f"Logged out user id={demo_id()}" in caplog.text
    for secret in ("nobody@example.com", "zebra-quartz-91", EMAIL, PASSWORD):
        assert secret not in caplog.text


# Logout and private pages

def test_logout(client):
    login(client)
    assert client.get("/logout").status_code == 405
    assert "user_id" in session_of(client)

    response = client.post("/logout")
    assert response.status_code == 302
    assert response.headers["Location"] == "/"
    assert session_of(client) == {}


def test_profile_requires_login(client):
    response = client.get("/profile")
    assert response.status_code == 302
    assert response.headers["Location"] == "/login"

    login(client)
    response = client.get("/profile")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"

    client.post("/logout")
    assert client.get("/profile").status_code == 302


def test_session_of_a_missing_user_is_cleared(client):
    set_session(client, user_id=9999)
    response = client.get("/profile")

    assert response.headers["Location"] == "/login"
    assert session_of(client) == {}


def test_nav_matches_login_state(client):
    visitor = client.get("/").text
    assert "Sign in</a>" in visitor
    assert "Get started</a>" in visitor
    assert "Sign out" not in visitor

    login(client)
    user = client.get("/").text
    assert "Sign out</button>" in user
    assert "Sign in</a>" not in user
    assert "Get started</a>" not in user


@pytest.mark.parametrize("path", ["/login", "/register"])
def test_logged_in_users_skip_the_forms(client, path):
    login(client)
    for response in (client.get(path), client.post(path, data=NEW_USER)):
        assert response.status_code == 302
        assert response.headers["Location"] == "/profile"
    assert user_count() == 1


# CSRF

@pytest.mark.parametrize("session_token", ["the-real-token", None])
@pytest.mark.parametrize("token", [None, "", "wrong", "प्रिया"])
@pytest.mark.parametrize("path", ["/register", "/login", "/logout"])
def test_bad_token_is_rejected(client, csrf_on, path, token, session_token):
    if path == "/logout":
        set_session(client, user_id=demo_id())
    if session_token:
        set_session(client, csrf_token=session_token)
    before = session_of(client)

    data = {**NEW_USER, "email": EMAIL if path == "/login" else NEW_USER["email"]}
    if path == "/login":
        data["password"] = PASSWORD
    if token is not None:
        data["csrf_token"] = token
    response = client.post(path, data=data)

    assert response.status_code == 400
    assert EXPIRED in response.text
    assert session_of(client) == before
    assert user_count() == 1


def test_rendered_tokens_are_accepted(client, csrf_on):
    def logout():
        token = token_from(client.get("/"))
        response = client.post("/logout", data={"csrf_token": token})
        assert response.headers["Location"] == "/"
        assert session_of(client) == {}

    token = token_from(client.get("/register"))
    response = client.post("/register", data={**NEW_USER, "csrf_token": token})
    assert response.headers["Location"] == "/profile"
    logout()

    token = token_from(client.get("/login"))
    data = {"email": EMAIL, "password": PASSWORD, "csrf_token": token}
    assert client.post("/login", data=data).headers["Location"] == "/profile"
    logout()


def test_visitor_logout_leaves_cookies_alone(client, csrf_on):
    # A cross-site POST arrives without the cookie, so it looks like this.
    # A Set-Cookie here would delete the real user's session.
    response = client.post("/logout")
    assert response.status_code == 302
    assert response.headers["Location"] == "/"
    assert "Set-Cookie" not in response.headers


def test_csrf_check_keeps_404_and_405(client, csrf_on):
    assert client.post("/terms").status_code == 405
    assert client.post("/no-such-page").status_code == 404


# Attempt limit

def test_limit_blocks_one_email_and_address(client, clock):
    create_user("Asha", NEW_USER["email"], NEW_USER["password"])
    for _ in range(5):
        assert login(client, password="wrong").status_code == 401

    response = login(client)
    assert response.status_code == 429
    assert BLOCKED in response.text
    assert "aria-invalid" not in response.text
    assert "user_id" not in session_of(client)

    # Another address and another email still work.
    other = {"REMOTE_ADDR": "10.0.0.9"}
    assert login(client, environ_base=other).status_code == 302
    client.post("/logout")
    response = login(client, NEW_USER["email"], NEW_USER["password"])
    assert response.status_code == 302


def test_limit_ends_after_15_minutes(client, clock):
    for _ in range(5):
        login(client, password="wrong")

    clock["now"] += 899
    assert login(client).status_code == 429
    clock["now"] += 1
    assert login(client).status_code == 302


def test_success_resets_the_count(client):
    for _ in range(4):
        login(client, password="wrong")
    assert login(client).status_code == 302
    client.post("/logout")
    for _ in range(5):
        assert login(client, password="wrong").status_code == 401


def test_empty_fields_do_not_count(client):
    for _ in range(6):
        login(client, password="")
    assert login(client).status_code == 302


def test_parallel_attempts_cannot_pass_the_limit(app):
    def attempt(_):
        return login(app.test_client(), password="wrong").status_code

    with ThreadPoolExecutor(10) as pool:
        statuses = list(pool.map(attempt, range(10)))
    assert sorted(statuses) == [401] * 5 + [429] * 5
