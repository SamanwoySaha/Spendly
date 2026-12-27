import hmac
import logging
import os
import re
import secrets
import threading
import time
from datetime import date, timedelta
from decimal import Decimal
from functools import wraps

from flask import (
    Flask,
    abort,
    flash,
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
    create_expense,
    create_user,
    get_category_totals,
    get_db,
    get_expense,
    get_recent_expenses,
    get_user_by_id,
    init_db,
    remove_expense,
    seed_db,
    update_expense,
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

EXPENSE_CATEGORIES = [
    "Food",
    "Transport",
    "Bills",
    "Health",
    "Entertainment",
    "Shopping",
    "Other",
]
# Checked before Decimal(), which also accepts forms such as nan and 1e5.
# The minus sign is let through so that -5 gets the range message.
AMOUNT_PATTERN = re.compile(r"-?([0-9]+(\.[0-9]{1,2})?|\.[0-9]{1,2})")
MIN_AMOUNT = Decimal("0.01")
MAX_AMOUNT = Decimal("9999999.99")
EARLIEST_EXPENSE_DATE = date(2000, 1, 1)
MAX_DAYS_AHEAD = 365
MAX_DESCRIPTION_LENGTH = 200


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
    return (
        render_template(
            "login.html", error=message, email=email, invalid_fields=invalid_fields
        ),
        status,
    )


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


def is_iso_date(value):
    """Return True if the text is a real date in exactly YYYY-MM-DD form."""
    try:
        # Python 3.11+ also parses forms such as 20261225, so compare as well.
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def validate_date_range(start, end):
    """Return (fields, message) for the first problem, or ((), None)."""
    if start and not is_iso_date(start):
        return ("start",), "Enter a valid From date."
    if end and not is_iso_date(end):
        return ("end",), "Enter a valid To date."
    # YYYY-MM-DD text sorts in date order.
    if start and end and start > end:
        return ("start", "end"), "From date must be on or before To date."
    return (), None


def applied_date_range(start, end):
    """Return the bounds to apply, or None for each if the range is invalid."""
    _, error = validate_date_range(start, end)
    if error:
        return None, None
    # Blank text also means no bound.
    return start or None, end or None


def latest_expense_date(today):
    """Return the last date an expense may have."""
    return today + timedelta(days=MAX_DAYS_AHEAD)


def validate_expense(amount, category, expense_date, description, today):
    """Return (field, message) for the first problem, or (None, None)."""
    if not amount:
        return "amount", "Enter an amount."
    if not AMOUNT_PATTERN.fullmatch(amount):
        return "amount", "Enter a plain amount, such as 1250 or 1250.50."
    if not MIN_AMOUNT <= Decimal(amount) <= MAX_AMOUNT:
        return "amount", (
            f"Amount must be between {format_inr(MIN_AMOUNT)} "
            f"and {format_inr(MAX_AMOUNT)}."
        )
    if category not in EXPENSE_CATEGORIES:
        return "category", "Choose a category from the list."
    if not is_iso_date(expense_date):
        return "date", "Enter a valid date."
    latest = latest_expense_date(today)
    if not EARLIEST_EXPENSE_DATE <= date.fromisoformat(expense_date) <= latest:
        return "date", (
            f"Date must be between {EARLIEST_EXPENSE_DATE.strftime('%d %b %Y')} "
            f"and {latest.strftime('%d %b %Y')}."
        )
    if len(description) > MAX_DESCRIPTION_LENGTH:
        return "description", (
            f"Description must be {MAX_DESCRIPTION_LENGTH} characters or fewer."
        )
    return None, None


def expense_form_options(today):
    """Return the categories and date limits for the expense form."""
    return {
        "categories": EXPENSE_CATEGORIES,
        "min_date": EARLIEST_EXPENSE_DATE.isoformat(),
        "max_date": latest_expense_date(today).isoformat(),
    }


def read_expense_form():
    """Return the submitted expense fields, trimmed."""
    return {
        "amount": request.form.get("amount", "").strip(),
        "category": request.form.get("category", "").strip(),
        "expense_date": request.form.get("date", "").strip(),
        "description": request.form.get("description", "").strip(),
    }


def get_date_presets(today):
    """Return (label, start, end) for each preset, as YYYY-MM-DD or None."""
    month_start = today.replace(day=1)
    # Day 1 plus 31 days is always in the next month.
    next_month_start = (month_start + timedelta(days=31)).replace(day=1)
    month_end = next_month_start - timedelta(days=1)
    last_month_end = month_start - timedelta(days=1)
    last_month_start = last_month_end.replace(day=1)
    week_start = today - timedelta(days=6)
    return [
        ("All time", None, None),
        ("Last 7 days", week_start.isoformat(), today.isoformat()),
        ("This month", month_start.isoformat(), month_end.isoformat()),
        ("Last month", last_month_start.isoformat(), last_month_end.isoformat()),
    ]


def describe_date_range(start, end):
    """Return the range in words. Each bound is YYYY-MM-DD or None."""
    first, last = (
        date.fromisoformat(bound).strftime("%d %b %Y") if bound else None
        for bound in (start, end)
    )
    if first and last:
        return f"Showing {first} to {last}"
    if first:
        return f"Showing from {first}"
    if last:
        return f"Showing up to {last}"
    return "Showing all time"


def build_date_filter(start, end, today):
    """Return the filter's state. After an error, all time is applied."""
    invalid_fields, error = validate_date_range(start, end)
    applied_start, applied_end = applied_date_range(start, end)
    return {
        "start": start,
        "end": end,
        "applied_start": applied_start,
        "applied_end": applied_end,
        "is_active": bool(applied_start or applied_end),
        "error": error,
        "invalid_fields": invalid_fields,
        "text": describe_date_range(applied_start, applied_end),
        "presets": [
            {
                "label": label,
                "start": preset_start,
                "end": preset_end,
                "is_current": (preset_start, preset_end)
                == (applied_start, applied_end),
            }
            for label, preset_start, preset_end in get_date_presets(today)
        ],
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
    if not expected or not hmac.compare_digest(expected.encode(), submitted.encode()):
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

    return (
        render_template(
            "register.html",
            error=error,
            error_field=error_field,
            name=name,
            email=email,
        ),
        status,
    )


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
    date_filter = build_date_filter(
        request.args.get("start", "").strip(),
        request.args.get("end", "").strip(),
        date.today(),
    )
    start, end = date_filter["applied_start"], date_filter["applied_end"]
    category_totals = get_category_totals(user_id, start=start, end=end)
    user = {
        "name": g.user["name"],
        "email": g.user["email"],
        "initials": get_initials(g.user["name"]),
        "member_since": parse_member_since(g.user["created_at"]),
    }
    transactions = [
        {**row, "date": date.fromisoformat(row["date"])}
        for row in get_recent_expenses(user_id, start=start, end=end)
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
        date_filter=date_filter,
    ), (400 if date_filter["error"] else 200)


@app.route("/expenses/add", methods=["GET", "POST"])
@login_required
def add_expense():
    today = date.today()
    form_options = expense_form_options(today)
    if request.method != "POST":
        return render_template(
            "add_expense.html", expense_date=today.isoformat(), **form_options
        )

    form = read_expense_form()
    error_field, error = validate_expense(**form, today=today)
    if error:
        return (
            render_template(
                "add_expense.html",
                error=error,
                error_field=error_field,
                **form,
                **form_options,
            ),
            400,
        )

    user_id = g.user["id"]
    expense_id = create_expense(
        user_id,
        float(form["amount"]),
        form["category"],
        form["expense_date"],
        form["description"] or None,
    )
    app.logger.info("Added expense id=%s user id=%s", expense_id, user_id)
    flash("Expense added.")
    return redirect(url_for("profile"))


# The limit is SQLite's largest integer, so a larger ID is a 404, not a 500.
@app.route("/expenses/<int(max=9223372036854775807):id>/edit", methods=["GET", "POST"])
@login_required
def edit_expense(id):
    user_id = g.user["id"]
    # Load it before reading the form, so another user's expense is always a 404.
    expense = get_expense(id, user_id)
    if expense is None:
        abort(404)

    start, end = applied_date_range(
        request.args.get("start", "").strip(),
        request.args.get("end", "").strip(),
    )
    # url_for leaves out a bound that is None.
    date_range = {"start": start, "end": end}

    today = date.today()
    page = {"expense_id": id, **date_range, **expense_form_options(today)}
    if request.method != "POST":
        return render_template(
            "edit_expense.html",
            amount=f"{expense['amount']:.2f}",
            category=expense["category"],
            expense_date=expense["date"],
            description=expense["description"] or "",
            **page,
        )

    form = read_expense_form()
    error_field, error = validate_expense(**form, today=today)
    if error:
        return (
            render_template(
                "edit_expense.html",
                error=error,
                error_field=error_field,
                **form,
                **page,
            ),
            400,
        )

    updated = update_expense(
        id,
        user_id,
        float(form["amount"]),
        form["category"],
        form["expense_date"],
        form["description"] or None,
    )
    # The expense was deleted after it was loaded above.
    if not updated:
        abort(404)
    app.logger.info("Updated expense id=%s user id=%s", id, user_id)
    flash("Expense updated.")
    return redirect(url_for("profile", **date_range))


# The ID limit is the same as on the edit route.
@app.route(
    "/expenses/<int(max=9223372036854775807):id>/delete", methods=["GET", "POST"]
)
@login_required
def delete_expense(id):
    user_id = g.user["id"]
    start, end = applied_date_range(
        request.args.get("start", "").strip(),
        request.args.get("end", "").strip(),
    )

    # HEAD also lands here, so only an actual POST may delete.
    if request.method != "POST":
        expense = get_expense(id, user_id)
        if expense is None:
            abort(404)
        return render_template(
            "delete_expense.html",
            expense={**expense, "date": date.fromisoformat(expense["date"])},
            start=start,
            end=end,
        )

    if not remove_expense(id, user_id):
        abort(404)
    app.logger.info("Deleted expense id=%s user id=%s", id, user_id)
    flash("Expense deleted.")
    return redirect(url_for("profile", start=start, end=end))


@app.route("/analytics")
@login_required
def analytics():
    return render_template("analytics.html")


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


if __name__ == "__main__":
    app.run(debug=True, port=5001)
