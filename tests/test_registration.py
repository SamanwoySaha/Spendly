import logging
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
from werkzeug.security import check_password_hash

from database.db import create_user, get_db

ROOT = Path(__file__).resolve().parent.parent
VALID = {"name": "Asha Rao", "email": "asha@example.com", "password": "s3cret-pass"}
DUPLICATE = "An account with this email already exists."
LONG_EMAIL = "a" * 250 + "@b.co"


def users():
    with closing(get_db()) as conn:
        return conn.execute("SELECT * FROM users ORDER BY id").fetchall()


def post(client, **changes):
    return client.post("/register", data={**VALID, **changes})


def test_get_shows_form(client):
    response = client.get("/register")
    assert response.status_code == 200
    assert 'action="/register"' in response.text
    assert 'value="None"' not in response.text
    assert "aria-invalid" not in response.text


def test_valid_post_creates_user_and_logs_in(client):
    with client.session_transaction() as session:
        session["stale"] = "value"

    response = post(client)

    assert response.status_code == 302
    assert response.headers["Location"] == "/profile"
    assert len(users()) == 2
    with client.session_transaction() as session:
        assert dict(session) == {"user_id": users()[-1]["id"]}


def test_password_is_hashed_and_not_trimmed(client):
    password = "  spaced pass  "
    post(client, password=password)

    stored = users()[-1]["password_hash"]
    assert stored != password
    assert check_password_hash(stored, password)


def test_name_and_email_are_normalised(client):
    post(client, name="  Asha Rao  ", email="  New@Example.COM ")
    assert users()[-1]["name"] == "Asha Rao"
    assert users()[-1]["email"] == "new@example.com"


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"name": ""}, "Enter your name."),
        ({"name": "   "}, "Enter your name."),
        ({"name": "a" * 101}, "Name must be 100 characters or fewer."),
        ({"email": ""}, "Enter a valid email address."),
        ({"email": "   "}, "Enter a valid email address."),
        ({"email": "a@b"}, "Enter a valid email address."),
        ({"email": "a b@c.com"}, "Enter a valid email address."),
        ({"email": LONG_EMAIL}, "Enter a valid email address."),
        ({"password": ""}, "Password must be at least 8 characters."),
        ({"password": "1234567"}, "Password must be at least 8 characters."),
        ({"password": "p" * 129}, "Password must be 128 characters or fewer."),
        ({"name": "", "password": "1"}, "Enter your name."),
    ],
)
def test_invalid_input_is_rejected(client, changes, message):
    response = post(client, **changes)

    assert response.status_code == 400
    assert message in response.text
    assert response.text.count('aria-invalid="true"') == 1
    assert len(users()) == 1


@pytest.mark.parametrize(
    "missing, message",
    [
        ("name", "Enter your name."),
        ("email", "Enter a valid email address."),
        ("password", "Password must be at least 8 characters."),
    ],
)
def test_missing_field_is_rejected(client, missing, message):
    data = {key: value for key, value in VALID.items() if key != missing}
    response = client.post("/register", data=data)

    assert response.status_code == 400
    assert message in response.text
    assert len(users()) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"name": "a" * 100},
        {"email": "a" * 249 + "@b.co"},
        {"password": "p" * 8},
        {"password": "p" * 128},
    ],
)
def test_boundary_values_are_accepted(client, changes):
    assert post(client, **changes).status_code == 302


def test_duplicate_email_is_rejected(client):
    response = post(client, email="DEMO@spendly.com")

    assert response.status_code == 409
    assert DUPLICATE in response.text
    assert len(users()) == 1


def test_create_user_duplicate_and_other_errors(app):
    assert isinstance(create_user("A", "a@example.com", "password1"), int)
    assert create_user("B", "a@example.com", "password2") is None
    with pytest.raises(sqlite3.IntegrityError):
        create_user(None, "c@example.com", "password3")


@pytest.mark.parametrize(
    "changes, status",
    [({"name": "a" * 101}, 400), ({"email": "demo@spendly.com"}, 409)],
)
def test_error_keeps_fields_but_not_password(client, changes, status):
    data = {**VALID, "password": "zebra-quartz-91", **changes}
    response = client.post("/register", data=data)

    assert response.status_code == status
    assert f'value="{data["name"]}"' in response.text
    assert f'value="{data["email"]}"' in response.text
    assert "zebra-quartz-91" not in response.text


def test_refilled_name_is_escaped_and_keeps_unicode(client):
    response = post(client, name="प्रिया <b>x</b>", password="short")

    assert "प्रिया &lt;b&gt;x&lt;/b&gt;" in response.text
    assert "<b>x</b>" not in response.text


def test_success_log_and_cookie_flags(app, client, caplog):
    with caplog.at_level(logging.INFO, logger=app.logger.name):
        response = post(client)

    assert f"Registered user id={users()[-1]['id']}" in caplog.text
    assert VALID["password"] not in caplog.text
    assert users()[-1]["password_hash"] not in caplog.text
    cookie = response.headers["Set-Cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie


@pytest.mark.parametrize("secret", ["from-the-environment", "", None])
def test_secret_key_configuration(tmp_path, secret):
    # A subprocess, because the app is configured once, at import time.
    env = {key: value for key, value in os.environ.items() if key != "SECRET_KEY"}
    if secret is not None:
        env["SECRET_KEY"] = secret
    script = (
        "import pathlib, sys, database.db\n"
        "database.db.DB_PATH = pathlib.Path(sys.argv[1])\n"
        "from app import app\n"
        "print(app.config['SECRET_KEY'])\n"
    )

    result = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path / "secret.db")],
        cwd=ROOT, env=env, capture_output=True, text=True, check=True,
    )

    if secret:
        assert result.stdout.strip() == secret
        assert "SECRET_KEY is not set" not in result.stderr
    else:
        assert len(result.stdout.strip()) == 64
        assert "SECRET_KEY is not set" in result.stderr
