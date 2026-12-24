import re
from pathlib import Path

import pytest
from flask import template_rendered

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "templates" / "profile.html"
STYLES = ROOT / "static" / "css" / "profile.css"
HEX_COLOUR = re.compile(r"#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b", re.I)
CATEGORIES = [
    "Shopping", "Bills", "Food", "Health", "Entertainment", "Other", "Transport",
]


def login(client):
    client.post(
        "/login", data={"email": "demo@spendly.com", "password": "demo123"}
    )


def register(client, name):
    client.post("/register", data={
        "name": name, "email": "asha@example.com", "password": "s3cret-pass",
    })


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
    assert "Member since 01 Oct 2026" in page


def test_summary_stats(page):
    stats = re.findall(r"<dt[^>]*>(.*?)</dt>\s*<dd[^>]*>(.*?)</dd>", page)
    assert stats == [
        ("Total spent", "₹6,839.00"),
        ("Transactions", "8"),
        ("Top category", "Shopping"),
    ]


def test_transactions_newest_first(page):
    body = re.search(r"<tbody>(.*?)</tbody>", page, re.S)[1]
    rows = [
        [re.sub(r"<[^>]+>", "", cell) for cell in re.findall(r"<td.*?</td>", row)]
        for row in body.split("</tr>")[:-1]
    ]
    assert rows == [
        ["27 Nov 2026", "Dinner with friends", "Food", "₹780.00"],
        ["23 Nov 2026", "Gift wrapping", "Other", "₹300.00"],
        ["19 Nov 2026", "Running shoes", "Shopping", "₹2,200.00"],
        ["15 Nov 2026", "Movie tickets", "Entertainment", "₹499.00"],
        ["11 Nov 2026", "Pharmacy", "Health", "₹640.00"],
        ["08 Nov 2026", "Electricity bill", "Bills", "₹1,850.00"],
        ["05 Nov 2026", "Metro card recharge", "Transport", "₹120.00"],
        ["02 Nov 2026", "Groceries", "Food", "₹450.00"],
    ]
    badges = re.findall(r'class="profile-badge category-(\w+)">(\w+)<', body)
    assert badges == [(row[2].lower(), row[2]) for row in rows]


def test_category_breakdown(page):
    section = page.split("Spending by category</h2>")[1]
    assert re.findall(r"<span>(.*?)</span>", section) == CATEGORIES
    assert re.findall(r'<span class="profile-amount">(.*?)</span>', section) == [
        "₹2,200.00", "₹1,850.00", "₹1,230.00", "₹640.00", "₹499.00",
        "₹300.00", "₹120.00",
    ]
    assert 'category-shopping" value="2200.0" max="6839.0"' in section


def test_every_category_has_a_colour():
    global_styles = (ROOT / "static" / "css" / "style.css").read_text()
    for name in map(str.lower, CATEGORIES):
        assert f"--category-{name}:" in global_styles
        rule = f".category-{name} {{ --category-color: var(--category-{name}); }}"
        assert rule in STYLES.read_text()


def test_sample_data_is_consistent(app, client):
    login(client)
    contexts = []

    def record(sender, template, context, **extra):
        contexts.append(context)

    with template_rendered.connected_to(record, app):
        client.get("/profile")

    stats = contexts[0]["stats"]
    transactions = contexts[0]["transactions"]
    categories = contexts[0]["categories"]
    totals = {}
    for row in transactions:
        totals[row["category"]] = totals.get(row["category"], 0) + row["amount"]

    assert totals == {row["name"]: row["total"] for row in categories}
    assert sum(totals.values()) == stats["total_spent"]
    assert len(transactions) == stats["transaction_count"]
    assert max(totals, key=totals.get) == stats["top_category"]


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
