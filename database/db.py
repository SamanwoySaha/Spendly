import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

from werkzeug.security import generate_password_hash

DB_PATH = Path(__file__).resolve().parent.parent / "expense_tracker.db"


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
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute(
            """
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
            """
        )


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
                (user_id, amount, category,
                 today.replace(day=day).isoformat(), description)
                for day, amount, category, description in sample_expenses
            ],
        )
