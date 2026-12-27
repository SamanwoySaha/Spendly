"""Tests for spec 08: edit expense."""

import logging
import re
from contextlib import closing
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest

from database import db
from database.db import get_db
from tests.test_add_expense import (
    AMOUNT_RANGE,
    BAD_CATEGORY,
    BAD_DATE,
    CATEGORIES,
    EXPIRED,
    FIELDS,
    LONG_DESCRIPTION,
    NO_AMOUNT,
    PLAIN_AMOUNT,
    assert_error,
    chosen_categories,
    field_of,
    flashes,
    form,
    options_of,
    set_today,
    token_from,
    user_id,
    with_class,
)
from tests.test_profile import add_expenses, register, rows_of, stats_of
from tests.test_profile_filter import Page

ROOT = Path(__file__).resolve().parent.parent
UPDATED = "Expense updated."
# The latest date allowed when today is 2026-12-27.
DATE_RANGE = "Date must be between 01 Jan 2000 and 27 Dec 2027."
OLD_STAMP = "2001-02-03 04:05:06"
MARCH_2025 = {"start": "2025-03-01", "end": "2025-03-31"}


def add(
    user_id, amount=450, category="Food", day="2025-03-10", description="Groceries"
):
    """Insert one expense and return its id."""
    add_expenses(user_id, (amount, category, day, description))
    with closing(get_db()) as conn:
        return conn.execute("SELECT MAX(id) FROM expenses").fetchone()[0]


def all_rows():
    """Return every expense, with every column, as tuples."""
    with closing(get_db()) as conn:
        return [
            tuple(row)
            for row in conn.execute(
                "SELECT id, user_id, amount, category, date, description, "
                "created_at FROM expenses ORDER BY id"
            )
        ]


def row_of(expense_id):
    matches = [row for row in all_rows() if row[0] == expense_id]
    assert len(matches) == 1
    return matches[0]


def values_of(expense_id):
    """Return (amount, category, date, description)."""
    return row_of(expense_id)[2:6]


def run_sql(statement, parameters=()):
    with closing(get_db()) as conn, conn:
        conn.execute(statement, parameters)


def url(expense_id, query=None):
    path = f"/expenses/{expense_id}/edit"
    return f"{path}?{urlencode(query)}" if query else path


def split(address):
    """Return (path, query), keeping blank query values visible."""
    parts = urlsplit(address)
    query = parse_qs(parts.query, keep_blank_values=True)
    return parts.path, {name: values[0] for name, values in query.items()}


def open_form(client, expense_id, query=None):
    response = client.get(url(expense_id, query))
    assert response.status_code == 200
    return Page(response.text)


def form_of(page):
    """Return the form that holds the expense fields."""
    forms = [p for p in field_of(page, "amount").parents if p.tag == "form"]
    assert len(forms) == 1
    return forms[0]


def back_link(page):
    links = [a for a in page.all("a") if a.text == "Back to profile"]
    assert len(links) == 1
    return links[0].attrs.get("href")


def edit_links(page):
    return [a for a in page.all("a") if a.text == "Edit"]


def save(client, expense_id, data, query=None):
    """Post a form that must be accepted and return the response."""
    response = client.post(url(expense_id, query), data=data)
    assert response.status_code == 302
    assert split(response.headers["Location"])[0] == "/profile"
    return response


def assert_rejected(client, expense_id, data, field, message):
    before = all_rows()
    page = assert_error(client.post(url(expense_id), data=data), field, message)
    assert all_rows() == before
    return page


def assert_not_found(response):
    assert response.status_code == 404
    assert "<title>404 Not Found</title>" in response.text


@pytest.fixture
def expense_id(user_id):
    """The logged-in user's only expense: 450 in Food."""
    return add(user_id)


# --- Profile table (T-1, T-2, T-13, FR-1, FR-8, section 13) ------------------


def test_every_profile_row_has_its_own_edit_link(client, user_id):
    oldest = add(user_id, 30, "Food", "2025-03-08", None)
    groceries = add(user_id, 450, "Food", "2025-03-10", "Groceries")
    water = add(user_id, 100, "Bills", "2025-03-09", "Water")

    page = Page(client.get("/profile").text)

    headers = page.all("th")
    assert len(headers) == 5
    assert headers[-1].text == "Actions"
    assert headers[-1].attrs.get("scope") == "col"
    links = edit_links(page)
    assert [(a.attrs.get("href"), a.attrs.get("aria-label")) for a in links] == [
        (url(groceries), "Edit Groceries, 10 Mar 2025"),
        (url(water), "Edit Water, 09 Mar 2025"),
        (url(oldest), "Edit Food, 08 Mar 2025"),
    ]
    cells = [
        td
        for td in page.all("td")
        if "profile-actions" in td.attrs.get("class", "").split()
    ]
    assert len(cells) == 3
    for cell, link in zip(cells, links):
        assert cell in link.parents
        assert cell.text == "Edit Delete"
    rows = [row for row in page.all("tr") if any(p.tag == "tbody" for p in row.parents)]
    assert len(rows) == 3
    for row, cell in zip(rows, cells):
        inside = [td for td in page.all("td") if row in td.parents]
        assert len(inside) == 5
        assert inside[-1] is cell


@pytest.mark.parametrize("query", [None, MARCH_2025])
def test_profile_without_expenses_has_no_table_or_edit_link(client, user_id, query):
    response = client.get("/profile", query_string=query)

    assert response.status_code == 200
    page = Page(response.text)
    assert page.all("table") == []
    assert edit_links(page) == []


@pytest.mark.parametrize(
    "query, carried",
    [
        (MARCH_2025, MARCH_2025),
        ({"start": "2025-03-01"}, {"start": "2025-03-01"}),
        ({"end": "2025-03-31"}, {"end": "2025-03-31"}),
        ({"start": "", "end": ""}, {}),
        ({"start": " 2025-03-01 ", "end": "\t2025-03-31 "}, MARCH_2025),
        (None, {}),
    ],
)
def test_edit_links_carry_the_applied_dates(client, expense_id, query, carried):
    response = client.get("/profile", query_string=query)

    assert response.status_code == 200
    links = edit_links(Page(response.text))
    assert [split(a.attrs["href"]) for a in links] == [
        (url(expense_id), carried),
    ]


@pytest.mark.parametrize(
    "query",
    [
        {"start": "2025-02-30"},
        {"start": "2025-03-31", "end": "2025-03-01"},
        {"start": "2025-03-01", "end": "abc"},
    ],
)
def test_edit_links_carry_no_dates_after_a_filter_error(client, expense_id, query):
    response = client.get("/profile", query_string=query)

    assert response.status_code == 400
    links = edit_links(Page(response.text))
    assert [a.attrs.get("href") for a in links] == [url(expense_id)]


def test_edit_link_has_accent_focus_outline():
    styles = (ROOT / "static" / "css" / "profile.css").read_text()
    focus_rules = [
        body
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", styles)
        if ".profile-actions" in selector and ":focus-visible" in selector
    ]

    assert any(
        re.search(r"outline:\s*2px solid var\(--accent\)", body) for body in focus_rules
    )


# --- The filled-in form (T-3, T-4, FR-2, BR-3, EC-8 to EC-11) ----------------


def test_form_opens_with_the_stored_values(client, expense_id, set_today):
    set_today(2026, 12, 27)

    response = client.get(url(expense_id))

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    page = Page(response.text)
    assert field_of(page, "amount").attrs.get("value") == "450.00"
    assert chosen_categories(page) == ["Food"]
    assert field_of(page, "date").attrs.get("value") == "2025-03-10"
    assert field_of(page, "description").attrs.get("value") == "Groceries"
    assert [(o.attrs.get("value", o.text), o.text) for o in options_of(page)] == [
        ("", "Choose a category")
    ] + [(name, name) for name in CATEGORIES]
    assert field_of(page, "date").attrs.get("min") == "2000-01-01"
    assert field_of(page, "date").attrs.get("max") == "2027-12-27"
    assert page.alerts() == []
    assert not [e for e in page.elements if e.attrs.get("aria-invalid") == "true"]


def test_edit_page_has_its_own_title_heading_button_and_links(client, expense_id):
    html = client.get(url(expense_id)).text
    page = Page(html)

    assert [t.text for t in page.all("title")] == ["Edit expense — Spendly"]
    headings = with_class(page, "auth-title")
    assert [(h.tag, h.text) for h in headings] == [("h1", "Edit expense")]
    assert [s.text for s in with_class(page, "auth-subtitle")] == [
        "Change the details of this expense",
    ]
    edit_form = form_of(page)
    assert edit_form.attrs.get("method", "").lower() == "post"
    assert edit_form.attrs.get("action") == url(expense_id)
    assert "data-single-submit" in edit_form.attrs
    for name in FIELDS:
        field = field_of(page, name)
        assert edit_form in field.parents
        labels = [
            label
            for label in page.all("label")
            if label in field.parents
            or (field.attrs.get("id") and label.attrs.get("for") == field.attrs["id"])
        ]
        assert len(labels) == 1
    buttons = [b for b in page.all("button") if edit_form in b.parents]
    assert [b.text for b in buttons] == ["Save changes"]
    tokens = [
        e
        for e in page.all("input")
        if e.attrs.get("name") == "csrf_token" and edit_form in e.parents
    ]
    assert len(tokens) == 1
    assert tokens[0].attrs.get("value")
    assert back_link(page) == "/profile"
    assert 'href="/static/css/add_expense.css"' in html


@pytest.mark.parametrize(
    "stored, shown_amount",
    [
        (450.0, "450.00"),
        (1250.5, "1250.50"),
        (0.01, "0.01"),
        (9999999.99, "9999999.99"),
    ],
)
def test_stored_amount_is_shown_with_two_decimals(
    client, user_id, stored, shown_amount
):
    page = open_form(client, add(user_id, amount=stored))

    assert field_of(page, "amount").attrs.get("value") == shown_amount


def test_null_description_opens_as_a_blank_field(client, user_id):
    page = open_form(client, add(user_id, description=None))

    assert field_of(page, "description").attrs.get("value", "") == ""
    for element in page.elements:
        if element.tag in ("input", "select", "option"):
            assert "None" not in element.attrs.values()


@pytest.mark.parametrize(
    "description",
    [
        "\"><script>alert('x')</script>",
        'Tom\'s "special" <b>lunch</b> & tea',
        "' onfocus='alert(1)",
        "चाय 😀",
    ],
)
def test_description_is_escaped_in_the_field_and_the_link(client, user_id, description):
    expense = add(user_id, description=description)

    response = client.get(url(expense))

    assert response.status_code == 200
    field = field_of(Page(response.text), "description")
    assert field.attrs.get("value") == description
    assert "onfocus" not in field.attrs
    assert "<script>alert" not in response.text
    assert "<b>lunch</b>" not in response.text

    html = client.get("/profile").text
    assert "<script>alert" not in html
    assert "<b>lunch</b>" not in html
    assert Page(rows_of(html)[0][1]).text == description
    links = edit_links(Page(html))
    assert [a.attrs.get("aria-label") for a in links] == [
        f"Edit {description}, 10 Mar 2025",
    ]
    assert "onfocus" not in links[0].attrs


def test_category_outside_the_list_must_be_chosen_again(client, user_id):
    expense = add(user_id, category="Travel")

    page = open_form(client, expense)

    assert chosen_categories(page) in ([], [""])
    assert [(o.attrs.get("value", o.text), o.text) for o in options_of(page)][0] == (
        "",
        "Choose a category",
    )
    assert_rejected(client, expense, form(category=""), "category", BAD_CATEGORY)

    save(client, expense, form(category="Food"))
    assert values_of(expense)[1] == "Food"


def test_amount_with_extra_decimals_is_shown_and_saved_rounded(client, user_id):
    expense = add(user_id, amount=12.3456)

    page = open_form(client, expense)
    shown_amount = field_of(page, "amount").attrs.get("value")
    assert shown_amount == "12.35"

    save(client, expense, form(amount=shown_amount))
    assert values_of(expense)[0] == 12.35


@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_reading_the_form_never_changes_data(client, expense_id, method):
    before = all_rows()

    response = client.open(
        url(expense_id),
        method=method,
        query_string={"amount": "99", "category": "Bills"},
    )

    assert response.status_code == 200
    assert all_rows() == before


# --- Saving (T-5 to T-7, FR-3, BR-2, BR-4, BR-5) -----------------------------


def test_saving_changes_only_the_four_fields_of_that_expense(
    client, user_id, expense_id
):
    add(user_id, 100, "Bills", "2025-03-01", "Water")
    run_sql("UPDATE expenses SET created_at = ?", (OLD_STAMP,))
    before = all_rows()
    with closing(get_db()) as conn:
        users = [tuple(r) for r in conn.execute("SELECT * FROM users")]

    response = save(
        client,
        expense_id,
        form(
            amount="1250.50",
            category="Health",
            date="2024-11-05",
            description="Pharmacy run",
        ),
    )

    assert response.headers["Location"] == "/profile"
    assert response.headers["Cache-Control"] == "no-store"
    assert row_of(expense_id) == (
        expense_id,
        user_id,
        1250.5,
        "Health",
        "2024-11-05",
        "Pharmacy run",
        OLD_STAMP,
    )
    after = all_rows()
    assert [r for r in after if r[0] != expense_id] == [
        r for r in before if r[0] != expense_id
    ]
    assert len(after) == len(before)
    with closing(get_db()) as conn:
        assert [tuple(r) for r in conn.execute("SELECT * FROM users")] == users


def test_surrounding_whitespace_is_trimmed_from_every_field(client, expense_id):
    save(
        client,
        expense_id,
        form(
            amount=" 500 ",
            category="\tBills ",
            date=" 2025-03-11\n",
            description="  Tea and toast  ",
        ),
    )

    assert values_of(expense_id) == (
        500.0,
        "Bills",
        "2025-03-11",
        "Tea and toast",
    )


def test_sql_in_the_description_is_stored_as_plain_text(client, expense_id):
    payload = "'); DROP TABLE expenses; --"

    save(client, expense_id, form(description=payload))

    assert values_of(expense_id)[3] == payload


def test_id_user_id_and_created_at_in_the_form_are_ignored(app):
    asha, ravi = app.test_client(), app.test_client()
    asha_id = register(asha, "Asha")
    ravi_id = register(ravi, "Ravi", "ravi@example.com")
    target = add(asha_id)
    own_other = add(asha_id, description="Other")
    theirs = add(ravi_id, description="Ravi lunch")
    run_sql("UPDATE expenses SET created_at = ?", (OLD_STAMP,))
    before = all_rows()

    for other in (own_other, theirs):
        save(
            asha,
            target,
            form(
                amount="500",
                id=str(other),
                user_id=str(ravi_id),
                created_at="1999-01-01 00:00:00",
            ),
        )

        assert row_of(target) == (
            target,
            asha_id,
            500.0,
            "Food",
            "2025-03-10",
            "Lunch",
            OLD_STAMP,
        )
        assert [r for r in all_rows() if r[0] != target] == [
            r for r in before if r[0] != target
        ]


@pytest.mark.parametrize("description", ["Groceries", None])
def test_saving_without_changes_succeeds(client, user_id, description):
    expense = add(user_id, description=description)
    before = all_rows()
    page = open_form(client, expense)
    data = {
        name: field_of(page, name).attrs.get("value", "")
        for name in ("amount", "date", "description")
    }
    data["category"] = chosen_categories(page)[0]

    response = save(client, expense, data)

    assert response.headers["Location"] == "/profile"
    assert all_rows() == before
    assert flashes(Page(client.get("/profile").text)) == [UPDATED]


def test_last_save_from_two_tabs_wins_without_a_warning(client, expense_id):
    open_form(client, expense_id)
    open_form(client, expense_id)

    save(client, expense_id, form(amount="10", description="First tab"))
    save(client, expense_id, form(amount="20", description="Second tab"))

    assert values_of(expense_id) == (
        20.0,
        "Food",
        "2025-03-10",
        "Second tab",
    )
    page = Page(client.get("/profile").text)
    assert set(flashes(page)) == {UPDATED}
    assert page.alerts() == []


# --- Message and totals (T-8, FR-4, US-1, EC-15) -----------------------------


def test_message_shows_once_and_totals_use_the_new_amount(client, user_id, expense_id):
    add(user_id, 100, "Bills", "2025-03-01", "Water")
    assert stats_of(client.get("/profile").text) == ["₹550.00", "2", "Food"]

    save(client, expense_id, form(amount="500", description="Groceries"))
    saved = all_rows()
    first = client.get("/profile")

    assert first.status_code == 200
    page = Page(first.text)
    assert flashes(page) == [UPDATED]
    message = with_class(page, "flash-message")[0]
    assert page.elements.index(message) < page.elements.index(page.all("h1")[0])
    assert stats_of(first.text) == ["₹600.00", "2", "Food"]
    assert rows_of(first.text)[0] == [
        "10 Mar 2025",
        "Groceries",
        "Food",
        "₹500.00",
    ]

    second = client.get("/profile")

    assert flashes(Page(second.text)) == []
    assert UPDATED not in second.text
    assert stats_of(second.text) == ["₹600.00", "2", "Food"]
    assert all_rows() == saved


# --- Validation (T-9 to T-12, FR-5 to FR-7, section 12, EC-5, EC-7) ----------


@pytest.mark.parametrize(
    "field, value, message",
    [
        ("amount", "", NO_AMOUNT),
        ("amount", "   ", NO_AMOUNT),
        ("amount", "12.345", PLAIN_AMOUNT),
        ("amount", "1,250", PLAIN_AMOUNT),
        ("amount", "1e3", PLAIN_AMOUNT),
        ("amount", "nan", PLAIN_AMOUNT),
        ("amount", "1; DROP TABLE expenses; --", PLAIN_AMOUNT),
        ("amount", "0", AMOUNT_RANGE),
        ("amount", "-5", AMOUNT_RANGE),
        ("amount", "10000000", AMOUNT_RANGE),
        ("amount", "9" * 400, AMOUNT_RANGE),
        ("category", "", BAD_CATEGORY),
        ("category", "Travel", BAD_CATEGORY),
        ("category", "food", BAD_CATEGORY),
        ("category", "Food'; DROP TABLE expenses; --", BAD_CATEGORY),
        ("date", "", BAD_DATE),
        ("date", "2026-02-30", BAD_DATE),
        ("date", "20261225", BAD_DATE),
        ("date", "25/12/2026", BAD_DATE),
        ("date", "1999-12-31", DATE_RANGE),
        ("date", "2027-12-28", DATE_RANGE),
        ("description", "a" * 201, LONG_DESCRIPTION),
        ("description", "😀" * 201, LONG_DESCRIPTION),
    ],
)
def test_invalid_value_is_rejected_and_nothing_changes(
    client, expense_id, set_today, field, value, message
):
    set_today(2026, 12, 27)

    page = assert_rejected(client, expense_id, form(**{field: value}), field, message)

    assert [t.text for t in page.all("title")] == ["Edit expense — Spendly"]
    assert form_of(page).attrs.get("action") == url(expense_id)


@pytest.mark.parametrize(
    "missing, field, message",
    [
        (["amount"], "amount", NO_AMOUNT),
        (["category"], "category", BAD_CATEGORY),
        (["date"], "date", BAD_DATE),
        (FIELDS, "amount", NO_AMOUNT),
    ],
)
def test_missing_field_counts_as_blank(client, expense_id, missing, field, message):
    data = form(**{name: None for name in missing})

    assert_rejected(client, expense_id, data, field, message)


@pytest.mark.parametrize(
    "changes, field, message",
    [
        (
            {"amount": "", "category": "", "date": "", "description": "a" * 201},
            "amount",
            NO_AMOUNT,
        ),
        (
            {"amount": "abc", "category": "Travel", "date": "abc"},
            "amount",
            PLAIN_AMOUNT,
        ),
        ({"amount": "0", "category": "Travel", "date": "abc"}, "amount", AMOUNT_RANGE),
        (
            {"category": "Travel", "date": "abc", "description": "a" * 201},
            "category",
            BAD_CATEGORY,
        ),
        ({"date": "abc", "description": "a" * 201}, "date", BAD_DATE),
    ],
)
def test_only_the_first_problem_is_reported(
    client, expense_id, changes, field, message
):
    assert_rejected(client, expense_id, form(**changes), field, message)


@pytest.mark.parametrize(
    "field, value",
    [
        ("amount", "0.01"),
        ("amount", "9999999.99"),
        ("date", "2000-01-01"),
        ("date", "2027-12-27"),
        ("description", "a" * 200),
        ("description", "क" * 200),
        ("description", "😀" * 200),
    ],
)
def test_boundary_value_is_saved(client, expense_id, set_today, field, value):
    set_today(2026, 12, 27)

    save(client, expense_id, form(**{field: value}))

    stored = row_of(expense_id)[{"amount": 2, "date": 4, "description": 5}[field]]
    assert stored == (float(value) if field == "amount" else value)


def test_form_holds_the_submitted_values_after_an_error(client, expense_id):
    data = form(
        amount="abc",
        category="Bills",
        date="2025-04-01",
        description="New note",
    )

    page = assert_rejected(client, expense_id, data, "amount", PLAIN_AMOUNT)

    assert field_of(page, "amount").attrs.get("value") == "abc"
    assert chosen_categories(page) == ["Bills"]
    assert field_of(page, "date").attrs.get("value") == "2025-04-01"
    assert field_of(page, "description").attrs.get("value") == "New note"


def test_stored_values_do_not_return_for_blank_or_unknown_entries(client, expense_id):
    data = form(amount="", category="Travel", date="", description="")

    page = assert_rejected(client, expense_id, data, "amount", NO_AMOUNT)

    assert field_of(page, "amount").attrs.get("value", "") == ""
    assert [v for v in chosen_categories(page) if v] == []
    assert field_of(page, "date").attrs.get("value", "") == ""
    assert field_of(page, "description").attrs.get("value", "") == ""


def test_html_entered_in_the_form_is_escaped_after_an_error(client, expense_id):
    payload = '"><script>alert("x")</script>'
    data = form(amount=payload, description=payload)

    response = client.post(url(expense_id), data=data)

    page = assert_error(response, "amount", PLAIN_AMOUNT)
    assert payload not in response.text
    assert field_of(page, "amount").attrs.get("value") == payload
    assert field_of(page, "description").attrs.get("value") == payload


@pytest.mark.parametrize("description", ["", "   ", " \t\r\n ", None])
def test_blank_description_is_stored_as_null(client, expense_id, description):
    save(client, expense_id, form(description=description))

    assert values_of(expense_id)[3] is None
    html = client.get("/profile").text
    assert rows_of(html)[0][1] == "—"
    assert [a.attrs.get("aria-label") for a in edit_links(Page(html))] == [
        "Edit Food, 10 Mar 2025",
    ]


# --- Keeping the date range (T-14, T-15, FR-8, FR-9, BR-6, EC-6, EC-13) ------


@pytest.mark.parametrize(
    "query, carried",
    [
        (MARCH_2025, MARCH_2025),
        ({"start": "2025-03-01"}, {"start": "2025-03-01"}),
        ({"end": "2025-03-31"}, {"end": "2025-03-31"}),
        ({"start": "2025-03-01", "end": ""}, {"start": "2025-03-01"}),
        ({"start": "", "end": "2025-03-31"}, {"end": "2025-03-31"}),
        (
            {"start": "2025-03-10", "end": "2025-03-10"},
            {"start": "2025-03-10", "end": "2025-03-10"},
        ),
        ({"start": " 2025-03-01 ", "end": "\t2025-03-31 "}, MARCH_2025),
    ],
)
def test_valid_dates_are_kept_by_the_form_errors_and_redirect(
    client, expense_id, query, carried
):
    page = open_form(client, expense_id, query)

    assert split(form_of(page).attrs["action"]) == (url(expense_id), carried)
    assert split(back_link(page)) == ("/profile", carried)

    rejected = client.post(url(expense_id, query), data=form(amount="0"))
    page = assert_error(rejected, "amount", AMOUNT_RANGE)
    assert split(form_of(page).attrs["action"]) == (url(expense_id), carried)
    assert split(back_link(page)) == ("/profile", carried)

    response = save(client, expense_id, form(amount="500"), query)
    assert split(response.headers["Location"]) == ("/profile", carried)


def test_editing_from_a_filtered_profile_returns_to_it(client, expense_id):
    filtered = "/profile?start=2025-03-01&end=2025-03-31"
    profile = Page(client.get(filtered).text)
    link = edit_links(profile)[0].attrs["href"]
    before = all_rows()

    page = Page(client.get(link).text)
    assert back_link(page) == filtered
    assert client.get(back_link(page)).status_code == 200
    assert all_rows() == before

    response = client.post(form_of(page).attrs["action"], data=form(amount="500"))

    assert response.status_code == 302
    assert response.headers["Location"] == filtered
    html = client.get(response.headers["Location"]).text
    assert flashes(Page(html)) == [UPDATED]
    assert stats_of(html) == ["₹500.00", "1", "Food"]


def test_expense_moved_outside_the_filter_is_saved_but_not_listed(
    client, user_id, expense_id
):
    add(user_id, 100, "Bills", "2025-03-01", "Water")

    response = save(client, expense_id, form(date="2025-04-15"), MARCH_2025)

    assert values_of(expense_id)[2] == "2025-04-15"
    html = client.get(response.headers["Location"]).text
    assert flashes(Page(html)) == [UPDATED]
    assert [row[1] for row in rows_of(html)] == ["Water"]
    assert stats_of(html) == ["₹100.00", "1", "Bills"]


@pytest.mark.parametrize(
    "query",
    [
        {"start": "2025-02-30"},
        {"end": "abc"},
        {"start": "2025-03-31", "end": "2025-03-01"},
        {"start": "abc", "end": "2025-03-31"},
        {"start": "2025-03-01", "end": "2025-02-30"},
        {"start": "https://example.com"},
        {"start": "'; DROP TABLE expenses; --"},
        {"start": '"><script>alert(1)</script>'},
        {"start": "", "end": ""},
        {"start": "   ", "end": " \t "},
        {"next": "https://example.com"},
    ],
)
def test_invalid_or_blank_dates_are_dropped(client, expense_id, query):
    response = client.get(url(expense_id, query))

    assert response.status_code == 200
    assert "<script>alert" not in response.text
    page = Page(response.text)
    assert page.alerts() == []
    assert form_of(page).attrs.get("action") == url(expense_id)
    assert back_link(page) == "/profile"

    rejected = client.post(url(expense_id, query), data=form(amount="0"))
    page = assert_error(rejected, "amount", AMOUNT_RANGE)
    assert form_of(page).attrs.get("action") == url(expense_id)
    assert back_link(page) == "/profile"

    response = save(client, expense_id, form(amount="500"), query)
    assert response.headers["Location"] == "/profile"
    assert values_of(expense_id)[0] == 500.0


# --- Ownership and missing records (T-16 to T-18, FR-10, EC-1 to EC-4) -------


@pytest.mark.parametrize(
    "method, data",
    [
        ("GET", None),
        ("POST", form(amount="1", description="Taken over")),
        ("POST", form(amount="0", category="Travel")),
    ],
    ids=["get", "valid-post", "invalid-post"],
)
def test_another_users_expense_looks_like_a_missing_one(app, method, data):
    asha, ravi = app.test_client(), app.test_client()
    register(asha, "Asha")
    ravi_id = register(ravi, "Ravi", "ravi@example.com")
    theirs = add(ravi_id, description="Ravi private lunch")
    before = all_rows()

    for query in (None, MARCH_2025):
        foreign = asha.open(url(theirs, query), method=method, data=data)
        missing = asha.open(url(999999, query), method=method, data=data)

        assert_not_found(foreign)
        assert_not_found(missing)
        assert foreign.data == missing.data
        assert "Ravi private lunch" not in foreign.text
    assert all_rows() == before


@pytest.mark.parametrize("method", ["GET", "POST"])
@pytest.mark.parametrize(
    "bad_id",
    [
        "0",
        "999999",
        "9223372036854775807",
        "-1",
        "abc",
        "1.5",
        "9223372036854775808",
        "99999999999999999999999999",
    ],
)
def test_missing_or_malformed_id_is_404(client, expense_id, method, bad_id):
    before = all_rows()

    response = client.open(
        url(bad_id), method=method, data=form() if method == "POST" else None
    )

    assert_not_found(response)
    assert all_rows() == before


@pytest.mark.parametrize("bad_id", ["-1", "abc", "9223372036854775808"])
def test_malformed_id_is_404_for_a_visitor_too(client, bad_id):
    assert client.get(url(bad_id)).status_code == 404


@pytest.mark.parametrize("amount", ["500", "0"], ids=["valid", "invalid"])
def test_saving_an_expense_deleted_meanwhile_is_404(client, expense_id, amount):
    open_form(client, expense_id)
    run_sql("DELETE FROM expenses WHERE id = ?", (expense_id,))
    before = all_rows()

    response = client.post(url(expense_id), data=form(amount=amount))

    assert_not_found(response)
    assert all_rows() == before


def test_update_that_matches_no_row_is_404(client, expense_id):
    run_sql(
        "CREATE TRIGGER skip_update BEFORE UPDATE ON expenses "
        "BEGIN SELECT RAISE(IGNORE); END"
    )
    before = all_rows()

    response = client.post(url(expense_id), data=form(amount="500"))

    assert_not_found(response)
    assert all_rows() == before
    assert flashes(Page(client.get("/profile").text)) == []


# --- Visitors and CSRF (T-19, T-20, FR-11, FR-12, section 9, EC-16) ----------


@pytest.mark.parametrize("method", ["GET", "POST"])
@pytest.mark.parametrize("query", [None, MARCH_2025], ids=["plain", "dated"])
def test_visitor_is_redirected_to_login_and_nothing_changes(client, method, query):
    with closing(get_db()) as conn:
        real = conn.execute("SELECT MIN(id) FROM expenses").fetchone()[0]
    before = all_rows()

    for expense in (real, 1, 999999):
        response = client.open(
            url(expense, query),
            method=method,
            data=form() if method == "POST" else None,
        )

        assert response.status_code == 302
        assert response.headers["Location"] == "/login"
    assert all_rows() == before


def test_visitor_post_checks_the_token_before_the_login(app, client, monkeypatch):
    monkeypatch.setitem(app.config, "CSRF_ENABLED", True)
    token = token_from(client, "/login")
    before = all_rows()

    for expense in (before[0][0], 999999):
        rejected = client.post(url(expense), data=form())
        assert rejected.status_code == 400
        assert EXPIRED in Page(rejected.text).text

        redirected = client.post(url(expense), data=form(csrf_token=token))
        assert redirected.status_code == 302
        assert redirected.headers["Location"] == "/login"
    assert all_rows() == before


def test_post_needs_a_valid_csrf_token(app, client, expense_id, monkeypatch):
    # expense_id logged the client in first: that needs CSRF checks off.
    monkeypatch.setitem(app.config, "CSRF_ENABLED", True)
    token = token_from(client, url(expense_id))
    before = all_rows()

    for expense in (expense_id, 999999):
        for data in (
            form(),
            form(csrf_token="wrong"),
            form(csrf_token=""),
        ):
            response = client.post(url(expense), data=data)
            assert response.status_code == 400
            assert EXPIRED in Page(response.text).text
            assert all_rows() == before

    save(client, expense_id, form(amount="500", csrf_token=token))
    assert values_of(expense_id)[0] == 500.0


def test_submitting_after_logout_is_rejected(app, client, expense_id, monkeypatch):
    monkeypatch.setitem(app.config, "CSRF_ENABLED", True)
    token = token_from(client, url(expense_id))
    logout = client.post("/logout", data={"csrf_token": token})
    assert logout.status_code == 302
    before = all_rows()

    response = client.post(url(expense_id), data=form(csrf_token=token))

    assert response.status_code == 400
    assert EXPIRED in Page(response.text).text
    assert all_rows() == before


# --- Database functions (T-21, section 11) -----------------------------------


@pytest.mark.parametrize("description", ["Groceries", None])
def test_get_expense_returns_only_the_owners_row(client, user_id, description):
    other_id = db.create_user("Ravi", "ravi@example.com", "s3cret-pass")
    expense = add(user_id, description=description)

    assert dict(db.get_expense(expense, user_id)) == {
        "id": expense,
        "amount": 450.0,
        "category": "Food",
        "date": "2025-03-10",
        "description": description,
    }
    assert db.get_expense(expense, other_id) is None
    assert db.get_expense(999999, user_id) is None


def test_update_expense_changes_only_the_owners_row(client, user_id):
    other_id = db.create_user("Ravi", "ravi@example.com", "s3cret-pass")
    expense = add(user_id)
    add(user_id, description="Untouched")
    run_sql("UPDATE expenses SET created_at = ?", (OLD_STAMP,))
    before = all_rows()
    changes = (500.0, "Bills", "2025-04-01", "Changed")

    assert db.update_expense(expense, other_id, *changes) is False
    assert db.update_expense(999999, user_id, *changes) is False
    assert all_rows() == before

    assert db.update_expense(expense, user_id, *changes) is True
    assert row_of(expense) == (expense, user_id, *changes, OLD_STAMP)
    assert all_rows()[:-2] == before[:-2]
    assert all_rows()[-1] == before[-1]

    # A row whose values do not change still counts as matched.
    assert db.update_expense(expense, user_id, *changes) is True


def test_recent_expenses_include_the_id(client, user_id):
    expense = add(user_id)

    rows = db.get_recent_expenses(user_id)

    assert [row["id"] for row in rows] == [expense]


# --- Logging, session and failures (T-22, T-23, sections 10, 15, 19) ---------


def test_saving_logs_the_ids_and_nothing_private(client, user_id, expense_id, caplog):
    caplog.set_level(logging.DEBUG)
    caplog.clear()

    save(
        client,
        expense_id,
        form(
            amount="31337.25",
            description="Private clinic visit",
        ),
    )

    message = f"Updated expense id={expense_id} user id={user_id}"
    assert [
        record.levelno for record in caplog.records if record.getMessage() == message
    ] == [logging.INFO]
    for private in (
        "31337",
        "31,337",
        "Private clinic visit",
        "asha@example.com",
    ):
        assert private not in caplog.text


def test_flash_message_in_the_session_holds_no_private_data(client, expense_id):
    save(
        client,
        expense_id,
        form(
            amount="31337.25",
            description="Private clinic visit",
        ),
    )

    with client.session_transaction() as session:
        assert [text for _, text in session["_flashes"]] == [UPDATED]
        stored = str(dict(session))

    assert "31337" not in stored
    assert "Private clinic visit" not in stored


def test_failed_database_write_returns_500_and_changes_nothing(
    app, client, expense_id, monkeypatch
):
    monkeypatch.setitem(app.config, "PROPAGATE_EXCEPTIONS", False)
    run_sql(
        "CREATE TRIGGER refuse_update BEFORE UPDATE ON expenses "
        "BEGIN SELECT RAISE(ABORT, 'write refused'); END"
    )
    before = all_rows()

    response = client.post(url(expense_id), data=form(amount="500"))

    assert response.status_code == 500
    assert "Internal Server Error" in response.text
    assert all_rows() == before
    assert flashes(Page(client.get("/profile").text)) == []
