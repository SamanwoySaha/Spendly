import logging
import os
import re
import secrets

from flask import Flask, redirect, render_template, request, session, url_for

from database.db import create_user, get_db, init_db, seed_db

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

with app.app_context():
    init_db()
    seed_db()


EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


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


@app.route("/login")
def login():
    return render_template("login.html")


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/logout")
def logout():
    return "Logout — coming in Step 3"


@app.route("/profile")
def profile():
    return "Profile page — coming in Step 4"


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
