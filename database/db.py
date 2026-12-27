import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

DB_PATH = Path(__file__).resolve().parent.parent / "expense_tracker.db"
# Checked when an email is unknown, so both failures take similar time.
DUMMY_PASSWORD_HASH = generate_password_hash("no account uses this")


def get_db():
    """Return a new SQLite connection. The caller must close it."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create all tables. Safe to call repeatedly."""
    # `closing` closes the connection; `conn` commits or rolls back.
    with closing(get_db()) as conn, conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now'))
            )
            """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                amount REAL NOT NULL,
                category TEXT NOT NULL,
                date TEXT NOT NULL,
                description TEXT,
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
            """)


def create_user(name, email, password):
    """Insert a user and return the new id, or None if the email is taken."""
    # Hash before connecting so no lock is held while hashing.
    password_hash = generate_password_hash(password)
    try:
        with closing(get_db()) as conn, conn:
            return conn.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                (name, email, password_hash),
            ).lastrowid
    except sqlite3.IntegrityError as exc:
        if "UNIQUE constraint failed: users.email" in str(exc):
            return None
        raise


def authenticate_user(email, password):
    """Return the user's id if the credentials match, else None."""
    # Registration allows nothing longer, so do not spend a hash on it.
    if len(email) > 254 or len(password) > 128:
        return None
    with closing(get_db()) as conn:
        user = conn.execute(
            "SELECT id, password_hash FROM users WHERE email = ?", (email,)
        ).fetchone()

    password_hash = user["password_hash"] if user else DUMMY_PASSWORD_HASH
    matches = check_password_hash(password_hash, password)
    return user["id"] if user and matches else None


def get_user_by_id(user_id):
    """Return the user's id, name, email and created_at, or None if missing."""
    with closing(get_db()) as conn:
        return conn.execute(
            "SELECT id, name, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()


def create_expense(user_id, amount, category, expense_date, description):
    """Insert an expense and return the new id."""
    with closing(get_db()) as conn, conn:
        return conn.execute(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, amount, category, expense_date, description),
        ).lastrowid


def get_expense(expense_id, user_id):
    """Return the user's expense, or None if it is missing or not theirs."""
    with closing(get_db()) as conn:
        return conn.execute(
            "SELECT id, amount, category, date, description FROM expenses "
            "WHERE id = ? AND user_id = ?",
            (expense_id, user_id),
        ).fetchone()


def update_expense(expense_id, user_id, amount, category, expense_date, description):
    """Update the user's expense and return whether a row matched."""
    with closing(get_db()) as conn, conn:
        cursor = conn.execute(
            "UPDATE expenses "
            "SET amount = ?, category = ?, date = ?, description = ? "
            "WHERE id = ? AND user_id = ?",
            (amount, category, expense_date, description, expense_id, user_id),
        )
        # A row also counts when its values stay the same.
        return cursor.rowcount == 1


def remove_expense(expense_id, user_id):
    """Delete the user's expense and return whether a row was deleted."""
    with closing(get_db()) as conn, conn:
        cursor = conn.execute(
            "DELETE FROM expenses WHERE id = ? AND user_id = ?",
            (expense_id, user_id),
        )
        return cursor.rowcount == 1


def get_category_totals(user_id, start=None, end=None):
    """Return the user's total and count per category, largest total first.

    `start` and `end` are inclusive YYYY-MM-DD strings; None means no bound.
    """
    with closing(get_db()) as conn:
        # Round for ranking only, so totals that look equal are ties.
        return conn.execute(
            """
            SELECT category, SUM(amount) AS total, COUNT(*) AS count
            FROM expenses
            WHERE user_id = ?
                AND date >= COALESCE(?, date)
                AND date <= COALESCE(?, date)
            GROUP BY category
            ORDER BY ROUND(SUM(amount), 2) DESC, category
            """,
            (user_id, start, end),
        ).fetchall()


def get_recent_expenses(user_id, limit=10, start=None, end=None):
    """Return the user's newest expenses, at most `limit` of them.

    `start` and `end` are inclusive YYYY-MM-DD strings; None means no bound.
    """
    with closing(get_db()) as conn:
        return conn.execute(
            """
            SELECT id, date, description, category, amount
            FROM expenses
            WHERE user_id = ?
                AND date >= COALESCE(?, date)
                AND date <= COALESCE(?, date)
            ORDER BY date DESC, id DESC
            LIMIT ?
            """,
            (user_id, start, end, limit),
        ).fetchall()


def seed_db():
    """Insert demo data if there are no users yet."""
    # Days stop at 27 so they are valid in every month.
    sample_expenses = [
        (2, 450.0, "Food", "Groceries"),
        (5, 120.0, "Transport", "Metro card recharge"),
        (8, 1850.0, "Bills", "Electricity bill"),
        (11, 640.0, "Health", "Pharmacy"),
        (15, 499.0, "Entertainment", "Movie tickets"),
        (19, 2200.0, "Shopping", "Running shoes"),
        (23, 300.0, "Other", "Gift wrapping"),
        (27, 780.0, "Food", "Dinner with friends"),
    ]
    today = date.today()

    with closing(get_db()) as conn, conn:
        # Lock before checking so two processes cannot both seed.
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            return

        user_id = conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            ("Demo User", "demo@spendly.com", generate_password_hash("demo123")),
        ).lastrowid
        conn.executemany(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            [
                (
                    user_id,
                    amount,
                    category,
                    today.replace(day=day).isoformat(),
                    description,
                )
                for day, amount, category, description in sample_expenses
            ],
        )
