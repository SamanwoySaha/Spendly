import hmac
import logging
import os
import re
import secrets
import threading
import time
from datetime import date
from functools import wraps

from flask import (
    Flask,
    abort,
    g,
    make_response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from database.db import (
    authenticate_user,
    create_user,
    get_category_totals,
    get_db,
    get_recent_expenses,
    get_user_by_id,
    init_db,
    seed_db,
)

app = Flask(__name__)
# Set explicitly, or info messages are dropped under `python app.py`.
app.logger.setLevel(logging.INFO)

app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")
if not app.config["SECRET_KEY"]:
    app.config["SECRET_KEY"] = secrets.token_hex(32)
    app.logger.warning(
        "SECRET_KEY is not set; using a random key, so sessions end on restart."
    )
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
# Only tests turn this off.
app.config["CSRF_ENABLED"] = True

with app.app_context():
    init_db()
    seed_db()


EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")

MAX_LOGIN_ATTEMPTS = 5
LOGIN_WINDOW_SECONDS = 900
# (email, IP address) -> times of recent attempts that have not succeeded.
login_attempts = {}
login_attempts_lock = threading.Lock()


def validate_registration(name, email, password):
    """Return (field, message) for the first problem, or (None, None)."""
    if not name:
        return "name", "Enter your name."
    if len(name) > 100:
        return "name", "Name must be 100 characters or fewer."
    if len(email) > 254 or not EMAIL_PATTERN.fullmatch(email):
        return "email", "Enter a valid email address."
    if len(password) < 8:
        return "password", "Password must be at least 8 characters."
    if len(password) > 128:
        return "password", "Password must be 128 characters or fewer."
    return None, None


def record_login_attempt(key):
    """Record an attempt and return True, or return False if over the limit."""
    now = time.monotonic()
    with login_attempts_lock:
        for old_key, times in list(login_attempts.items()):
            recent = [t for t in times if now - t < LOGIN_WINDOW_SECONDS]
            if recent:
                login_attempts[old_key] = recent
            else:
                del login_attempts[old_key]

        if len(login_attempts.get(key, [])) >= MAX_LOGIN_ATTEMPTS:
            return False
        login_attempts.setdefault(key, []).append(now)
        return True


def clear_login_attempts(key):
    """Forget the attempts for a key after a successful login."""
    with login_attempts_lock:
        login_attempts.pop(key, None)


def render_login_error(message, status, email, invalid_fields=()):
    """Render the login form with an error. The password is never passed on."""
    return render_template(
        "login.html", error=message, email=email, invalid_fields=invalid_fields
    ), status


@app.template_filter("inr")
def format_inr(amount):
    """Format an amount in rupees with Indian digit grouping."""
    # Round first, so 99999.999 is grouped as 100000.00.
    text = f"{abs(amount):.2f}"
    sign = "-" if amount < 0 and float(text) else ""
    rupees, paise = text.split(".")
    head, tail = rupees[:-3], rupees[-3:]
    # Group the digits before the last three in twos.
    head = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head)
    grouped = f"{head},{tail}" if head else tail
    return f"{sign}₹{grouped}.{paise}"


def get_initials(name):
    """Return the first letters of the first and last words, upper-cased."""
    words = name.split()
    return "".join(word[0] for word in words[:1] + words[1:][-1:]).upper()


def parse_member_since(created_at):
    """Return the date part of a stored timestamp, or None if it is empty."""
    return date.fromisoformat(created_at[:10]) if created_at else None


def build_stats(category_totals):
    """Return the summary stats. The totals must be sorted largest first."""
    return {
        "total_spent": sum(row["total"] for row in category_totals),
        "transaction_count": sum(row["count"] for row in category_totals),
        "top_category": category_totals[0]["category"] if category_totals else None,
    }


# ------------------------------------------------------------------ #
# Request hooks — these run in the order they are defined             #
# ------------------------------------------------------------------ #

@app.before_request
def load_user():
    """Set g.user to the logged-in user, or None."""
    g.user = None
    if request.endpoint == "static" or "user_id" not in session:
        return
    g.user = get_user_by_id(session["user_id"])
    if g.user is None:
        session.clear()


@app.before_request
def check_csrf():
    """Reject a POST whose form token does not match the session's."""
    # The endpoint is None when the request is about to get a 404 or 405.
    if (
        not app.config["CSRF_ENABLED"]
        or request.method != "POST"
        or request.endpoint is None
    ):
        return
    # Nothing to protect, and it lets a second tab log out without an error.
    if request.endpoint == "logout" and g.user is None:
        return

    expected = session.get("csrf_token", "")
    submitted = request.form.get("csrf_token", "")
    # Compare bytes: compare_digest rejects non-ASCII strings.
    if not expected or not hmac.compare_digest(
        expected.encode(), submitted.encode()
    ):
        abort(
            400,
            description="Your form expired. Go back, reload the page and try again.",
        )


@app.before_request
def redirect_logged_in_user():
    """Keep logged-in users away from the login and registration forms."""
    if g.user and request.endpoint in ("login", "register"):
        return redirect(url_for("profile"))


@app.template_global()
def csrf_token():
    """Return the session's CSRF token, creating it on first use."""
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


def login_required(view):
    """Send visitors to the login page. Place it below @app.route."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("login"))
        response = make_response(view(*args, **kwargs))
        # Stop the back button from showing private pages after logout.
        response.headers["Cache-Control"] = "no-store"
        return response
    return wrapped


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    status = 400
    error_field, error = validate_registration(name, email, password)
    if not error:
        user_id = create_user(name, email, password)
        if user_id is not None:
            session.clear()
            session["user_id"] = user_id
            app.logger.info("Registered user id=%s", user_id)
            return redirect(url_for("profile"))
        status = 409
        error_field, error = "email", "An account with this email already exists."

    return render_template(
        "register.html",
        error=error,
        error_field=error_field,
        name=name,
        email=email,
    ), status


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method != "POST":
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    fields = {"email": email, "password": password}
    empty_fields = [name for name, value in fields.items() if not value]
    if empty_fields:
        return render_login_error(
            "Enter your email and password.", 400, email, empty_fields
        )

    # Valid emails have at most 254 characters; cut longer ones to save memory.
    attempt_key = (email[:255], request.remote_addr)
    if not record_login_attempt(attempt_key):
        app.logger.warning("Blocked login attempt from %s", request.remote_addr)
        return render_login_error(
            "Too many sign-in attempts. Wait 15 minutes and try again.", 429, email
        )

    user_id = authenticate_user(email, password)
    if user_id is None:
        app.logger.warning("Failed login attempt from %s", request.remote_addr)
        return render_login_error(
            "Invalid email or password.", 401, email, ["email", "password"]
        )

    clear_login_attempts(attempt_key)
    session.clear()
    session["user_id"] = user_id
    app.logger.info("Logged in user id=%s", user_id)
    return redirect(url_for("profile"))


@app.route("/logout", methods=["POST"])
def logout():
    # Leave a visitor's session alone. On a cross-site POST the browser holds
    # the cookie back, and clearing here would delete the real session.
    if g.user:
        session.clear()
        app.logger.info("Logged out user id=%s", g.user["id"])
    return redirect(url_for("landing"))


@app.route("/profile")
@login_required
def profile():
    user_id = g.user["id"]
    category_totals = get_category_totals(user_id)
    user = {
        "name": g.user["name"],
        "email": g.user["email"],
        "initials": get_initials(g.user["name"]),
        "member_since": parse_member_since(g.user["created_at"]),
    }
    transactions = [
        {**row, "date": date.fromisoformat(row["date"])}
        for row in get_recent_expenses(user_id)
    ]
    categories = [
        {"name": row["category"], "total": row["total"]} for row in category_totals
    ]
    return render_template(
        "profile.html",
        user=user,
        stats=build_stats(category_totals),
        transactions=transactions,
        categories=categories,
    )


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/expenses/add")
def add_expense():
    return "Add expense — coming in Step 7"


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
