import re
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from database.db import get_db

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "templates" / "profile.html"
STYLES = ROOT / "static" / "css" / "profile.css"
HEX_COLOUR = re.compile(r"#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b", re.I)
CATEGORIES = [
    "Shopping",
    "Bills",
    "Food",
    "Health",
    "Entertainment",
    "Other",
    "Transport",
]


def login(client):
    client.post("/login", data={"email": "demo@spendly.com", "password": "demo123"})


def register(client, name, email="asha@example.com"):
    """Register and log in, and return the new user's id."""
    client.post(
        "/register",
        data={
            "name": name,
            "email": email,
            "password": "s3cret-pass",
        },
    )
    with client.session_transaction() as session:
        return session["user_id"]


def add_expenses(user_id, *expenses):
    """Insert (amount, category, date, description) rows."""
    with closing(get_db()) as conn, conn:
        conn.executemany(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            [(user_id, *expense) for expense in expenses],
        )


def shown(value):
    """Format the date part of a database value as the page does."""
    return date.fromisoformat(value[:10]).strftime("%d %b %Y")


def stats_of(html):
    return re.findall(r"<dd[^>]*>\s*(.*?)\s*</dd>", html, re.S)


def rows_of(html):
    """Return the text of each cell in the transactions table, except actions."""
    body = re.search(r"<tbody>(.*?)</tbody>", html, re.S)[1]
    return [
        [
            re.sub(r"<[^>]+>", "", cell).strip()
            for cell in re.findall(r"<td.*?</td>", row, re.S)
            if 'class="profile-actions"' not in cell
        ]
        for row in body.split("</tr>")[:-1]
    ]


def categories_of(html):
    """Return (name, amount) for each category in the breakdown."""
    section = html.split("Spending by category</h2>")[1]
    return re.findall(
        r'<span>(.*?)</span>\s*<span class="profile-amount">(.*?)</span>', section
    )


def nav_link(html):
    """Return the opening tag and text of the profile link, or None."""
    return re.search(r'(<a [^>]*class="nav-user"[^>]*>)(.*?)</a>', html, re.S)


@pytest.fixture
def page(client):
    login(client)
    response = client.get("/profile")
    assert response.status_code == 200
    return response.text


def test_user_card(page):
    assert "<title>Profile — Spendly</title>" in page
    assert 'href="/static/css/profile.css"' in page
    assert '<h1 class="profile-name">Demo User</h1>' in page
    assert ">DU</div>" in page
    assert "demo@spendly.com" in page
    with closing(get_db()) as conn:
        created_at = conn.execute("SELECT created_at FROM users").fetchone()[0]
    assert f"Member since {shown(created_at)}" in page


def test_summary_stats(page):
    stats = re.findall(r"<dt[^>]*>(.*?)</dt>\s*<dd[^>]*>(.*?)</dd>", page)
    assert stats == [
        ("Total spent", "₹6,839.00"),
        ("Transactions", "8"),
        ("Top category", "Shopping"),
    ]


def test_transactions_newest_first(page):
    with closing(get_db()) as conn:
        dates = dict(conn.execute("SELECT description, date FROM expenses"))
    rows = rows_of(page)
    assert rows == [
        [shown(dates[description]), description, category, amount]
        for description, category, amount in [
            ("Dinner with friends", "Food", "₹780.00"),
            ("Gift wrapping", "Other", "₹300.00"),
            ("Running shoes", "Shopping", "₹2,200.00"),
            ("Movie tickets", "Entertainment", "₹499.00"),
            ("Pharmacy", "Health", "₹640.00"),
            ("Electricity bill", "Bills", "₹1,850.00"),
            ("Metro card recharge", "Transport", "₹120.00"),
            ("Groceries", "Food", "₹450.00"),
        ]
    ]
    badges = re.findall(r'class="profile-badge category-([\w-]+)">(.*?)<', page)
    assert badges == [(row[2].lower(), row[2]) for row in rows]


def test_category_breakdown(page):
    assert categories_of(page) == list(
        zip(
            CATEGORIES,
            [
                "₹2,200.00",
                "₹1,850.00",
                "₹1,230.00",
                "₹640.00",
                "₹499.00",
                "₹300.00",
                "₹120.00",
            ],
        )
    )
    assert 'category-shopping" value="2200.0" max="6839.0"' in page


def test_new_user_sees_the_empty_state(client):
    before = datetime.now(timezone.utc)
    register(client, "Asha")
    after = datetime.now(timezone.utc)
    html = client.get("/profile").text

    assert '<h1 class="profile-name">Asha</h1>' in html
    assert ">A</div>" in html
    assert "asha@example.com" in html
    # The two dates differ only if the test runs across midnight.
    joined = re.search(r"Member since (\d\d \w{3} \d{4})", html)[1]
    assert joined in {f"{day:%d %b %Y}" for day in (before, after)}

    assert stats_of(html) == ["₹0.00", "0", "None yet"]
    assert "Recent transactions</h2>" in html
    assert "Spending by category</h2>" in html
    assert re.findall(r'<p class="profile-empty">(.*?)</p>', html) == [
        "No expenses yet.",
        "Nothing to show yet.",
    ]
    for leftover in ("<table", "profile-table-wrap", "<progress", "<ul class"):
        assert leftover not in html.split("profile-stats")[1]


def test_users_see_only_their_own_data(app):
    asha, ravi = app.test_client(), app.test_client()
    asha_id = register(asha, "Asha")
    ravi_id = register(ravi, "ravi kumar das", "ravi@example.com")
    add_expenses(asha_id, (100000, "Bills", "2026-01-02", "Rent"))
    add_expenses(ravi_id, (250, "Food", "2026-01-03", "Lunch"))

    for client, other_id, initials, email, row in [
        (
            asha,
            ravi_id,
            "A",
            "asha@example.com",
            ["02 Jan 2026", "Rent", "Bills", "₹1,00,000.00"],
        ),
        (
            ravi,
            asha_id,
            "RD",
            "ravi@example.com",
            ["03 Jan 2026", "Lunch", "Food", "₹250.00"],
        ),
    ]:
        for path in ("/profile", f"/profile?user_id={other_id}"):
            html = client.get(path).text
            assert f">{initials}</div>" in html
            assert re.findall(r"\w+@example\.com", html) == [email]
            assert stats_of(html) == [row[3], "1", row[2]]
            assert rows_of(html) == [row]
            assert categories_of(html) == [(row[2], row[3])]


def test_table_is_capped_but_totals_are_not(client):
    # Future dates count too. Expense n costs n; 2 and 8 are the oldest.
    days = [5, 1, 9, 9, 3, 9, 7, 2, 7, 4, 8, 6]
    add_expenses(
        register(client, "Asha"),
        *[
            (n, "Bills" if n == 8 else "Food", f"2099-01-{day:02}", f"no {n}")
            for n, day in enumerate(days, start=1)
        ],
    )
    html = client.get("/profile").text

    assert [row[1] for row in rows_of(html)] == [
        f"no {n}" for n in (6, 4, 3, 11, 9, 7, 12, 1, 10, 5)
    ]
    assert stats_of(html) == ["₹78.00", "12", "Food"]
    assert categories_of(html) == [("Food", "₹70.00"), ("Bills", "₹8.00")]


@pytest.mark.parametrize(
    "expenses, amount",
    [
        ([(50, "Other"), (50, "Food")], "₹50.00"),
        # As floats, 0.1 + 0.2 is slightly more than 0.3.
        ([(0.1, "Other"), (0.2, "Other"), (0.3, "Food")], "₹0.30"),
    ],
)
def test_tied_categories_sort_by_name(client, expenses, amount):
    add_expenses(
        register(client, "Asha"),
        *[(*expense, "2026-01-02", "Tie") for expense in expenses],
    )
    html = client.get("/profile").text
    assert categories_of(html) == [("Food", amount), ("Other", amount)]
    assert stats_of(html)[2] == "Food"


@pytest.mark.parametrize(
    "value, expected",
    [
        (0, "₹0.00"),
        (999.5, "₹999.50"),
        (1000, "₹1,000.00"),
        (6839, "₹6,839.00"),
        (100000, "₹1,00,000.00"),
        (12345678.9, "₹1,23,45,678.90"),
        (-1000, "-₹1,000.00"),
        (-0.001, "₹0.00"),
        (99999.999, "₹1,00,000.00"),
    ],
)
def test_inr_filter(app, value, expected):
    assert app.jinja_env.filters["inr"](value) == expected


def test_missing_and_html_descriptions(client):
    add_expenses(
        register(client, "Asha"),
        (1, "Food", "2026-01-03", None),
        (1, "Food", "2026-01-02", ""),
        (1, "Food", "2026-01-01", "<b>Tea</b>"),
    )
    html = client.get("/profile").text
    assert [row[1] for row in rows_of(html)] == [
        "—",
        "—",
        "&lt;b&gt;Tea&lt;/b&gt;",
    ]


@pytest.mark.parametrize("created_at", [None, ""])
def test_missing_join_date_hides_the_line(client, created_at):
    user_id = register(client, "Asha")
    with closing(get_db()) as conn, conn:
        conn.execute(
            "UPDATE users SET created_at = ? WHERE id = ?", (created_at, user_id)
        )
    response = client.get("/profile")
    assert response.status_code == 200
    assert "Member since" not in response.text


def test_unknown_category_does_not_borrow_a_colour(client):
    add_expenses(register(client, "Asha"), (1, "Food delivery", "2026-01-02", "Pizza"))
    html = client.get("/profile").text
    assert re.findall(r'class="profile-(\w+) category-([^"]*)"', html) == [
        ("badge", "food-delivery"),
        ("bar", "food-delivery"),
    ]


def test_every_category_has_a_colour():
    global_styles = (ROOT / "static" / "css" / "style.css").read_text()
    for name in map(str.lower, CATEGORIES):
        assert f"--category-{name}:" in global_styles
        rule = f".category-{name} {{ --category-color: var(--category-{name}); }}"
        assert rule in STYLES.read_text()


def test_nav_links_to_profile(client):
    assert nav_link(client.get("/").text) is None

    register(client, "Asha")
    tag, text = nav_link(client.get("/").text).groups()
    assert text == "Asha"
    assert 'href="/profile"' in tag
    assert "aria-current" not in tag

    tag, text = nav_link(client.get("/profile").text).groups()
    assert text == "Asha"
    assert 'aria-current="page"' in tag


def test_nav_name_is_escaped(client):
    register(client, '"><b>Asha</b>')
    html = client.get("/").text
    assert "<b>Asha</b>" not in html
    assert html.count("&#34;&gt;&lt;b&gt;Asha&lt;/b&gt;") == 2


def test_no_hardcoded_styles():
    template = TEMPLATE.read_text()
    assert not HEX_COLOUR.search(template)
    assert not HEX_COLOUR.search(STYLES.read_text())
    assert not re.search(r"<style|\sstyle\s*=", template)
