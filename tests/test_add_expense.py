"""Tests for spec 07: add expense."""

import logging
import re
import sys
from contextlib import closing
from datetime import date
from pathlib import Path

import pytest

from database.db import get_db
from tests.test_profile import (
    add_expenses,
    categories_of,
    login,
    register,
    rows_of,
    shown,
    stats_of,
)
from tests.test_profile_filter import Page

ROOT = Path(__file__).resolve().parent.parent
URL = "/expenses/add"
ADDED = "Expense added."
CATEGORIES = [
    "Food", "Transport", "Bills", "Health", "Entertainment", "Shopping",
    "Other",
]
FIELDS = ["amount", "category", "date", "description"]

NO_AMOUNT = "Enter an amount."
PLAIN_AMOUNT = "Enter a plain amount, such as 1250 or 1250.50."
AMOUNT_RANGE = "Amount must be between ₹0.01 and ₹99,99,999.99."
BAD_CATEGORY = "Choose a category from the list."
BAD_DATE = "Enter a valid date."
DATE_RANGE = "Date must be between 01 Jan 2000 and 25 Dec 2027."
LONG_DESCRIPTION = "Description must be 200 characters or fewer."
EXPIRED = "Your form expired. Go back, reload the page and try again."


def form(**changes):
    """Return the fields of a valid expense. A value of None omits a field."""
    data = {
        "amount": "450",
        "category": "Food",
        "date": "2025-03-10",
        "description": "Lunch",
        **changes,
    }
    return {name: value for name, value in data.items() if value is not None}


def all_expenses():
    """Return (id, user_id, amount, category, date, description) tuples."""
    with closing(get_db()) as conn:
        return [
            tuple(row) for row in conn.execute(
                "SELECT id, user_id, amount, category, date, description "
                "FROM expenses ORDER BY id"
            )
        ]


def save(client, **changes):
    """Post a valid expense and return the one row it added."""
    before = all_expenses()
    response = client.post(URL, data=form(**changes))

    assert response.status_code == 302
    assert response.headers["Location"] == "/profile"
    after = all_expenses()
    assert after[:len(before)] == before
    assert len(after) == len(before) + 1
    return after[-1]


def field_of(page, name):
    fields = [
        e for e in page.elements
        if e.tag in ("input", "select") and e.attrs.get("name") == name
    ]
    assert len(fields) == 1, f"expected one {name!r} field"
    return fields[0]


def options_of(page):
    select = field_of(page, "category")
    assert select.tag == "select"
    return [o for o in page.all("option") if select in o.parents]


def chosen_categories(page):
    """Return the values of the options marked as selected."""
    return [
        o.attrs.get("value", o.text)
        for o in options_of(page) if "selected" in o.attrs
    ]


def with_class(page, name):
    return [
        e for e in page.elements if name in e.attrs.get("class", "").split()
    ]


def flashes(page):
    messages = with_class(page, "flash-message")
    for message in messages:
        assert message.attrs.get("role") == "status"
    return [message.text for message in messages]


def assert_error(response, field, message):
    """Check a rejected form and return the parsed page."""
    assert response.status_code == 400
    assert response.headers["Cache-Control"] == "no-store"
    page = Page(response.text)
    alerts = page.alerts()
    assert [alert.text for alert in alerts] == [message]
    assert alerts[0].attrs.get("id") == "expense-error"
    assert "auth-error" in alerts[0].attrs.get("class", "").split()
    invalid = [
        name for name in FIELDS
        if field_of(page, name).attrs.get("aria-invalid") == "true"
    ]
    assert invalid == [field]
    described = field_of(page, field).attrs.get("aria-describedby", "")
    assert "expense-error" in described.split()
    return page


def assert_rejected(client, data, field, message):
    before = all_expenses()
    page = assert_error(client.post(URL, data=data), field, message)
    assert all_expenses() == before
    return page


def token_from(client, path):
    """Return the CSRF token in the first form that has one."""
    tokens = [
        e.attrs.get("value", "")
        for e in Page(client.get(path).text).all("input")
        if e.attrs.get("name") == "csrf_token"
    ]
    assert tokens and tokens[0], f"no CSRF token on {path}"
    return tokens[0]


@pytest.fixture
def user_id(client):
    """Log the client in as a new user with no expenses."""
    return register(client, "Asha")


@pytest.fixture
def set_today(app, monkeypatch):
    """Fix the date that app.py sees as date.today()."""
    def set_today(year, month, day):
        class FixedDate(date):
            @classmethod
            def today(cls):
                return cls(year, month, day)

        monkeypatch.setattr(sys.modules["app"], "date", FixedDate)

    return set_today


# --- Access control (T-1, FR-1, section 9) -----------------------------------

@pytest.mark.parametrize("method", ["GET", "POST"])
def test_visitor_is_redirected_to_login_and_nothing_is_saved(client, method):
    before = all_expenses()
    response = client.open(
        URL, method=method, data=form() if method == "POST" else None
    )

    assert response.status_code == 302
    assert response.headers["Location"] == "/login"
    assert all_expenses() == before


def test_visitor_post_with_a_valid_token_is_redirected_to_login(
    app, client, monkeypatch
):
    monkeypatch.setitem(app.config, "CSRF_ENABLED", True)
    token = token_from(client, "/login")
    before = all_expenses()

    response = client.post(URL, data=form(csrf_token=token))

    assert response.status_code == 302
    assert response.headers["Location"] == "/login"
    assert all_expenses() == before


def test_visitor_post_without_a_token_is_rejected(app, client, monkeypatch):
    monkeypatch.setitem(app.config, "CSRF_ENABLED", True)
    before = all_expenses()

    response = client.post(URL, data=form())

    assert response.status_code == 400
    assert EXPIRED in Page(response.text).text
    assert all_expenses() == before


# --- The form (T-2, T-12, T-13, FR-6, FR-7, section 13) ----------------------

def test_form_page_has_its_headings_and_no_error(client, user_id):
    response = client.get(URL)

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    page = Page(response.text)
    assert [t.text for t in page.all("title")] == ["Add expense — Spendly"]
    assert [h.text for h in with_class(page, "auth-title")] == ["Add expense"]
    assert with_class(page, "auth-title")[0].tag == "h1"
    assert [s.text for s in with_class(page, "auth-subtitle")] == [
        "Record what you spent",
    ]
    assert page.alerts() == []
    assert flashes(page) == []
    assert not [e for e in page.elements if e.attrs.get("id") == "expense-error"]
    assert not [
        e for e in page.elements if e.attrs.get("aria-invalid") == "true"
    ]
    for element in page.elements:
        if element.tag in ("input", "select", "option"):
            assert "None" not in element.attrs.values()


def test_form_posts_with_a_token_and_single_submit(client, user_id):
    page = Page(client.get(URL).text)
    amount = field_of(page, "amount")
    forms = [p for p in amount.parents if p.tag == "form"]

    assert len(forms) == 1
    add_form = forms[0]
    assert add_form.attrs.get("method", "").lower() == "post"
    assert add_form.attrs.get("action") == URL
    assert "data-single-submit" in add_form.attrs
    for name in FIELDS:
        assert add_form in field_of(page, name).parents
    # The layout may hold other forms with their own token.
    tokens = [
        e for e in page.all("input")
        if e.attrs.get("name") == "csrf_token" and add_form in e.parents
    ]
    assert [e.attrs.get("type") for e in tokens] == ["hidden"]
    assert tokens[0].attrs.get("value")
    buttons = [b for b in page.all("button") if add_form in b.parents]
    assert [b.text for b in buttons] == ["Add expense"]
    assert "btn-submit" in buttons[0].attrs.get("class", "").split()
    back = [a for a in page.all("a") if a.text == "Back to profile"]
    assert [a.attrs.get("href") for a in back] == ["/profile"]
    assert any(
        "auth-switch" in p.attrs.get("class", "").split()
        for p in back[0].parents
    )


@pytest.mark.parametrize(
    "name, label",
    [
        ("amount", "Amount (₹)"),
        ("category", "Category"),
        ("date", "Date"),
        ("description", "Description (optional)"),
    ],
)
def test_every_field_has_a_visible_label(client, user_id, name, label):
    page = Page(client.get(URL).text)
    field = field_of(page, name)
    labels = [
        element for element in page.all("label")
        if element in field.parents
        or (field.attrs.get("id")
            and element.attrs.get("for") == field.attrs["id"])
    ]

    assert len(labels) == 1
    # A wrapping label's text also holds the text of the options.
    assert labels[0].text.startswith(label)


def test_fields_have_the_specified_attributes(client, user_id, set_today):
    set_today(2026, 12, 25)
    page = Page(client.get(URL).text)
    expected = {
        "amount": {
            "type": "number", "min": "0.01", "max": "9999999.99",
            "step": "0.01", "inputmode": "decimal",
        },
        "date": {"type": "date", "min": "2000-01-01", "max": "2027-12-25"},
        "description": {"type": "text", "maxlength": "200"},
    }

    for name, attributes in expected.items():
        attrs = field_of(page, name).attrs
        assert {key: attrs.get(key) for key in attributes} == attributes
    for name in ("amount", "category", "date"):
        assert "required" in field_of(page, name).attrs
    assert "required" not in field_of(page, "description").attrs
    assert "autofocus" in field_of(page, "amount").attrs


def test_select_offers_the_placeholder_then_the_categories(client, user_id):
    page = Page(client.get(URL).text)

    assert [
        (o.attrs.get("value", o.text), o.text) for o in options_of(page)
    ] == [("", "Choose a category")] + [(name, name) for name in CATEGORIES]
    assert chosen_categories(page) in ([], [""])


@pytest.mark.parametrize("today", [(2026, 12, 25), (2027, 1, 3)])
def test_new_form_holds_today_and_is_otherwise_blank(
    client, user_id, set_today, today
):
    set_today(*today)
    page = Page(client.get(URL).text)

    assert field_of(page, "date").attrs.get("value") == date(*today).isoformat()
    assert field_of(page, "amount").attrs.get("value", "") == ""
    assert field_of(page, "description").attrs.get("value", "") == ""


def test_query_parameters_are_ignored_on_get(client, user_id, set_today):
    set_today(2026, 12, 25)
    before = all_expenses()

    response = client.get(URL, query_string={
        "amount": "99", "category": "Bills", "date": "2001-02-03",
        "description": "from-the-url", "user_id": "1",
    })

    assert response.status_code == 200
    page = Page(response.text)
    assert field_of(page, "amount").attrs.get("value", "") == ""
    assert field_of(page, "date").attrs.get("value") == "2026-12-25"
    assert field_of(page, "description").attrs.get("value", "") == ""
    assert chosen_categories(page) in ([], [""])
    assert page.alerts() == []
    assert all_expenses() == before


def test_head_request_is_not_treated_as_a_submission(client, user_id):
    before = all_expenses()

    response = client.head(URL)

    assert response.status_code == 200
    assert all_expenses() == before


# --- Saving (T-3, T-4, FR-2, FR-3, BR-4, BR-6, EC-12) ------------------------

def test_valid_post_saves_one_expense_and_redirects(client, user_id):
    row = save(client, amount="1250.50", category="Health",
               date="2025-03-10", description="Pharmacy run")

    assert row[1:] == (user_id, 1250.5, "Health", "2025-03-10", "Pharmacy run")
    assert isinstance(row[2], float)


@pytest.mark.parametrize("category", CATEGORIES)
def test_every_category_can_be_saved(client, user_id, category):
    assert save(client, category=category)[3] == category


def test_surrounding_whitespace_is_trimmed_from_every_field(client, user_id):
    row = save(client, amount=" 450 ", category="\tFood ",
               date=" 2025-03-10\n", description="  Tea and toast  ")

    assert row[1:] == (user_id, 450.0, "Food", "2025-03-10", "Tea and toast")


def test_message_shows_once_and_totals_include_the_expense(client, user_id):
    add_expenses(user_id, (100, "Bills", "2025-03-01", "Water"))
    save(client, amount="450")
    saved = all_expenses()

    first = client.get("/profile")
    page = Page(first.text)

    assert first.status_code == 200
    assert flashes(page) == [ADDED]
    message = with_class(page, "flash-message")[0]
    assert "main" in [p.tag for p in message.parents]
    assert page.elements.index(message) < page.elements.index(page.all("h1")[0])
    assert stats_of(first.text) == ["₹550.00", "2", "Food"]
    assert categories_of(first.text) == [
        ("Food", "₹450.00"), ("Bills", "₹100.00"),
    ]
    assert rows_of(first.text)[0] == [
        shown("2025-03-10"), "Lunch", "Food", "₹450.00",
    ]

    second = client.get("/profile")

    assert flashes(Page(second.text)) == []
    assert ADDED not in second.text
    assert stats_of(second.text) == ["₹550.00", "2", "Food"]
    assert all_expenses() == saved


def test_no_message_area_without_a_message(client, user_id):
    for path in ("/profile", URL, "/"):
        assert flashes(Page(client.get(path).text)) == []


def test_session_holds_only_the_fixed_message(client, user_id):
    save(client, amount="31337.25", description="Private clinic visit")

    with client.session_transaction() as session:
        assert [text for _, text in session["_flashes"]] == [ADDED]
        stored = str(dict(session))

    assert "31337" not in stored
    assert "Private clinic visit" not in stored


def test_each_accepted_post_creates_one_expense(client, user_id):
    first = save(client)
    second = save(client)

    assert first[0] != second[0]
    assert first[1:] == second[1:]


def test_future_expense_counts_in_the_totals_at_once(
    client, user_id, set_today
):
    set_today(2026, 12, 25)
    save(client, amount="75", date="2027-06-01")

    assert stats_of(client.get("/profile").text) == ["₹75.00", "1", "Food"]


def test_expense_older_than_the_ten_newest_is_counted_but_not_listed(
    client, user_id
):
    add_expenses(user_id, *[
        (1, "Food", f"2025-02-{day:02}", f"newer {day}")
        for day in range(1, 11)
    ])
    save(client, amount="500", category="Bills", date="2025-01-01",
         description="Old bill")

    html = client.get("/profile").text

    assert flashes(Page(html)) == [ADDED]
    assert stats_of(html) == ["₹510.00", "11", "Bills"]
    rows = rows_of(html)
    assert len(rows) == 10
    assert "Old bill" not in [row[1] for row in rows]


# --- Amount (T-5, T-6, BR-1, EC-2 to EC-4) -----------------------------------

@pytest.mark.parametrize(
    "amount, message",
    [
        ("", NO_AMOUNT),
        ("   ", NO_AMOUNT),
        ("nan", PLAIN_AMOUNT),
        ("inf", PLAIN_AMOUNT),
        ("-inf", PLAIN_AMOUNT),
        ("Infinity", PLAIN_AMOUNT),
        ("1e5", PLAIN_AMOUNT),
        ("1e3", PLAIN_AMOUNT),
        ("1_000", PLAIN_AMOUNT),
        ("1,250", PLAIN_AMOUNT),
        ("12.345", PLAIN_AMOUNT),
        ("5.", PLAIN_AMOUNT),
        ("₹500", PLAIN_AMOUNT),
        ("५००", PLAIN_AMOUNT),
        ("abc", PLAIN_AMOUNT),
        ("1; DROP TABLE expenses; --", PLAIN_AMOUNT),
        ("0", AMOUNT_RANGE),
        ("0.00", AMOUNT_RANGE),
        ("-5", AMOUNT_RANGE),
        ("-0.01", AMOUNT_RANGE),
        ("10000000", AMOUNT_RANGE),
        ("10000000.00", AMOUNT_RANGE),
        ("9" * 400, AMOUNT_RANGE),
    ],
)
def test_invalid_amount_is_rejected(client, user_id, amount, message):
    assert_rejected(client, form(amount=amount), "amount", message)

    assert client.get("/profile").status_code == 200


@pytest.mark.parametrize(
    "amount, stored",
    [
        ("0.01", 0.01),
        ("9999999.99", 9999999.99),
        (".50", 0.5),
        (" 1250.5 ", 1250.5),
        ("1250", 1250.0),
        ("1250.50", 1250.5),
    ],
)
def test_valid_amount_is_saved(client, user_id, amount, stored):
    assert save(client, amount=amount)[2] == stored


# --- Category (T-7, FR-6, BR-2, EC-6) ----------------------------------------

@pytest.mark.parametrize(
    "category",
    [
        "", "   ", "food", "FOOD", "Travel", "Food'; DROP TABLE expenses; --",
        "<script>alert(1)</script>",
    ],
)
def test_category_outside_the_list_is_rejected(client, user_id, category):
    page = assert_rejected(
        client, form(category=category), "category", BAD_CATEGORY
    )

    assert chosen_categories(page) in ([], [""])
    assert [o.attrs.get("value", o.text) for o in options_of(page)] == [
        "", *CATEGORIES,
    ]


# --- Date (T-8, T-9, BR-3, EC-5) ---------------------------------------------

@pytest.mark.parametrize(
    "value, message",
    [
        ("1999-12-31", DATE_RANGE),
        ("2027-12-26", DATE_RANGE),
        ("0001-01-01", DATE_RANGE),
        ("9999-12-31", DATE_RANGE),
        ("", BAD_DATE),
        ("   ", BAD_DATE),
        ("2026-02-30", BAD_DATE),
        ("20261225", BAD_DATE),
        ("25/12/2026", BAD_DATE),
        ("2026-3-10", BAD_DATE),
        ("2026-03-10T00:00:00", BAD_DATE),
        ("2026-03-10' OR '1'='1", BAD_DATE),
    ],
)
def test_invalid_date_is_rejected(client, user_id, set_today, value, message):
    set_today(2026, 12, 25)

    assert_rejected(client, form(date=value), "date", message)


@pytest.mark.parametrize("value", ["2000-01-01", "2026-12-25", "2027-12-25"])
def test_date_within_the_limits_is_saved(client, user_id, set_today, value):
    set_today(2026, 12, 25)

    assert save(client, date=value)[4] == value


def test_latest_date_is_365_days_ahead_across_a_leap_day(
    client, user_id, set_today
):
    set_today(2027, 3, 1)

    assert save(client, date="2028-02-29")[4] == "2028-02-29"
    assert_rejected(
        client, form(date="2028-03-01"), "date",
        "Date must be between 01 Jan 2000 and 29 Feb 2028.",
    )


# --- Description (T-10, T-14, FR-8, EC-7 to EC-9) ----------------------------

@pytest.mark.parametrize("character", ["a", "क", "😀"])
def test_description_limit_is_200_characters(client, user_id, character):
    assert save(client, description=character * 200)[5] == character * 200

    page = assert_rejected(
        client, form(description=character * 201),
        "description", LONG_DESCRIPTION,
    )
    assert field_of(page, "description").attrs.get("value") == character * 201


def test_description_is_trimmed_before_its_length_is_checked(client, user_id):
    assert save(client, description=f"   {'a' * 200}   ")[5] == "a" * 200


@pytest.mark.parametrize("description", ["", "   ", " \t\r\n ", None])
def test_blank_description_is_stored_as_null(client, user_id, description):
    before = all_expenses()

    response = client.post(URL, data=form(description=description))

    assert response.status_code == 302
    after = all_expenses()
    assert len(after) == len(before) + 1
    assert after[-1][5] is None
    assert rows_of(client.get("/profile").text)[0][1] == "—"


def test_html_description_is_saved_as_typed_and_escaped(client, user_id):
    payload = "<script>alert('x')</script>"

    assert save(client, description=payload)[5] == payload

    html = client.get("/profile").text
    assert payload not in html
    assert "&lt;script&gt;" in html
    assert Page(rows_of(html)[0][1]).text == payload


def test_sql_in_the_description_is_plain_text(client, user_id):
    payload = "'); DROP TABLE expenses; --"

    assert save(client, description=payload)[5] == payload


# --- Errors keep the values (T-11, FR-5, EC-1, EC-14) ------------------------

@pytest.mark.parametrize(
    "changes, field, message",
    [
        ({"amount": "12.345"}, "amount", PLAIN_AMOUNT),
        ({"amount": "0"}, "amount", AMOUNT_RANGE),
        ({"category": "Travel"}, "category", BAD_CATEGORY),
        ({"date": "2026-02-30"}, "date", BAD_DATE),
        ({"date": "1999-12-31"}, "date", DATE_RANGE),
    ],
)
def test_submitted_values_are_kept_after_an_error(
    client, user_id, set_today, changes, field, message
):
    set_today(2026, 12, 25)
    payload = '"><script>alert("x")</script>'
    data = {**form(category="Shopping", description=payload), **changes}

    response = client.post(URL, data=data)
    page = assert_error(response, field, message)

    for name in ("amount", "date", "description"):
        assert field_of(page, name).attrs.get("value") == data[name]
    expected = [data["category"]] if data["category"] in CATEGORIES else []
    assert [v for v in chosen_categories(page) if v] == expected
    assert payload not in response.text
    assert "<script>alert" not in response.text


def test_html_in_the_amount_is_escaped(client, user_id):
    payload = '"><script>alert(1)</script>'

    response = client.post(URL, data=form(amount=payload))

    page = assert_error(response, "amount", PLAIN_AMOUNT)
    assert payload not in response.text
    assert field_of(page, "amount").attrs.get("value") == payload


@pytest.mark.parametrize(
    "changes, field, message",
    [
        ({"amount": "", "category": "", "date": "", "description": "a" * 201},
         "amount", NO_AMOUNT),
        ({"amount": "abc", "category": "Travel", "date": "abc"},
         "amount", PLAIN_AMOUNT),
        ({"amount": "0", "category": "Travel", "date": "abc"},
         "amount", AMOUNT_RANGE),
        ({"category": "Travel", "date": "abc", "description": "a" * 201},
         "category", BAD_CATEGORY),
        ({"date": "abc", "description": "a" * 201}, "date", BAD_DATE),
        ({"date": "1999-12-31", "description": "a" * 201},
         "date", DATE_RANGE),
    ],
)
def test_only_the_first_problem_is_reported(
    client, user_id, set_today, changes, field, message
):
    set_today(2026, 12, 25)

    assert_rejected(client, form(**changes), field, message)


# --- Missing and repeated fields (section 10) --------------------------------

@pytest.mark.parametrize(
    "missing, field, message",
    [
        (["amount"], "amount", NO_AMOUNT),
        (["category"], "category", BAD_CATEGORY),
        (["date"], "date", BAD_DATE),
        (FIELDS, "amount", NO_AMOUNT),
    ],
)
def test_missing_field_counts_as_blank(
    client, user_id, missing, field, message
):
    data = form(**{name: None for name in missing})

    assert_rejected(client, data, field, message)


@pytest.mark.parametrize(
    "name, first, second, column",
    [
        ("amount", "450", "0", 2),
        ("category", "Bills", "Travel", 3),
        ("date", "2025-03-10", "abc", 4),
        ("description", "first", "second", 5),
    ],
)
def test_first_value_of_a_repeated_field_is_saved(
    client, user_id, name, first, second, column
):
    row = save(client, **{name: [first, second]})

    expected = float(first) if name == "amount" else first
    assert row[column] == expected


@pytest.mark.parametrize(
    "name, first, second, message",
    [
        ("amount", "0", "450", AMOUNT_RANGE),
        ("category", "Travel", "Food", BAD_CATEGORY),
        ("date", "abc", "2025-03-10", BAD_DATE),
        ("description", "a" * 201, "short", LONG_DESCRIPTION),
    ],
)
def test_invalid_first_value_of_a_repeated_field_is_rejected(
    client, user_id, name, first, second, message
):
    assert_rejected(client, form(**{name: [first, second]}), name, message)


# --- Profile link (T-15, FR-9) -----------------------------------------------

@pytest.mark.parametrize("has_expenses", [False, True])
def test_profile_has_one_link_to_the_form(client, user_id, has_expenses):
    if has_expenses:
        add_expenses(user_id, (1, "Food", "2025-03-10", "Tea"))

    html = client.get("/profile").text
    page = Page(html)
    links = [a for a in page.all("a") if a.attrs.get("href") == URL]

    assert [a.text for a in links] == ["Add expense"]
    assert "btn-primary" in links[0].attrs.get("class", "").split()
    assert not any(
        "profile-empty" in p.attrs.get("class", "").split()
        for p in links[0].parents
    )
    assert "Recent transactions</h2>" in html


# --- Ownership (T-17, BR-5) --------------------------------------------------

def test_user_id_in_the_form_or_url_is_ignored(app):
    asha, ravi = app.test_client(), app.test_client()
    asha_id = register(asha, "Asha")
    ravi_id = register(ravi, "Ravi", "ravi@example.com")
    before = all_expenses()

    response = asha.post(
        URL, query_string={"user_id": ravi_id}, data=form(user_id=ravi_id)
    )

    assert response.status_code == 302
    after = all_expenses()
    assert after[:-1] == before
    assert after[-1][1] == asha_id
    ravi_page = ravi.get("/profile").text
    assert stats_of(ravi_page) == ["₹0.00", "0", "None yet"]
    assert flashes(Page(ravi_page)) == []
    assert stats_of(asha.get("/profile").text) == ["₹450.00", "1", "Food"]


# --- CSRF (T-16, FR-10, EC-13) -----------------------------------------------

def test_post_needs_a_valid_csrf_token(app, client, user_id, monkeypatch):
    # The client logged in first: the helper needs CSRF checks off.
    monkeypatch.setitem(app.config, "CSRF_ENABLED", True)
    token = token_from(client, URL)
    before = all_expenses()

    for data in (form(), form(csrf_token="wrong"), form(csrf_token="")):
        response = client.post(URL, data=data)
        assert response.status_code == 400
        assert EXPIRED in Page(response.text).text
        assert all_expenses() == before

    row = save(client, csrf_token=token)
    assert row[1] == user_id


def test_submitting_after_logout_is_rejected(
    app, client, user_id, monkeypatch
):
    monkeypatch.setitem(app.config, "CSRF_ENABLED", True)
    token = token_from(client, URL)
    logout = client.post("/logout", data={"csrf_token": token})
    assert logout.status_code == 302
    before = all_expenses()

    response = client.post(URL, data=form(csrf_token=token))

    assert response.status_code == 400
    assert EXPIRED in Page(response.text).text
    assert all_expenses() == before


# --- Logging (T-18, section 19) ----------------------------------------------

def test_saving_logs_the_ids_and_nothing_private(client, user_id, caplog):
    caplog.set_level(logging.DEBUG)
    caplog.clear()

    row = save(client, amount="31337.25", description="Private clinic visit")

    message = f"Added expense id={row[0]} user id={user_id}"
    assert [
        record.levelno for record in caplog.records
        if record.getMessage() == message
    ] == [logging.INFO]
    for private in (
        "31337", "31,337", "Private clinic visit", "asha@example.com",
    ):
        assert private not in caplog.text


def test_rejected_post_logs_nothing_private(client, user_id, caplog):
    caplog.set_level(logging.DEBUG)
    caplog.clear()

    assert_rejected(
        client,
        form(amount="31337.25", category="Travel",
             description="Private clinic visit"),
        "category", BAD_CATEGORY,
    )

    for private in ("31337", "Private clinic visit", "asha@example.com"):
        assert private not in caplog.text


# --- Database (sections 10 and 11) -------------------------------------------

def test_failed_database_write_returns_500_and_saves_nothing(
    app, client, user_id, monkeypatch
):
    monkeypatch.setitem(app.config, "PROPAGATE_EXCEPTIONS", False)
    with closing(get_db()) as conn, conn:
        conn.execute(
            "CREATE TRIGGER refuse_expense BEFORE INSERT ON expenses "
            "BEGIN SELECT RAISE(ABORT, 'write refused'); END"
        )
    before = all_expenses()

    response = client.post(URL, data=form())

    assert response.status_code == 500
    assert "Internal Server Error" in response.text
    assert all_expenses() == before
    assert flashes(Page(client.get("/profile").text)) == []


@pytest.mark.parametrize(
    "description", [None, "Tea", "'); DROP TABLE expenses; --"]
)
def test_create_expense_inserts_one_row_and_returns_its_id(
    client, user_id, description
):
    from database.db import create_expense

    before = all_expenses()

    expense_id = create_expense(
        user_id=user_id, amount=12.5, category="Food",
        expense_date="2025-03-10", description=description,
    )

    assert all_expenses() == before + [
        (expense_id, user_id, 12.5, "Food", "2025-03-10", description),
    ]


# --- Styles (section 13) -----------------------------------------------------

def test_form_page_has_its_own_stylesheet_with_a_focus_outline(
    client, user_id
):
    html = client.get(URL).text

    assert 'href="/static/css/add_expense.css"' in html
    styles = (ROOT / "static" / "css" / "add_expense.css").read_text()
    assert ":focus-visible" in styles
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b\s*[;}!]", styles)
    assert not re.search(r"<style|\sstyle\s*=", html)


def test_flash_message_is_styled_with_the_accent_tokens():
    styles = (ROOT / "static" / "css" / "style.css").read_text()
    rules = "".join(re.findall(r"\.flash-message[^{}]*\{([^}]*)\}", styles))

    assert "var(--accent-light)" in rules
    assert "var(--accent)" in rules


def test_demo_user_total_rises_by_the_saved_amount(client):
    login(client)
    before = stats_of(client.get("/profile").text)
    assert before[:2] == ["₹6,839.00", "8"]

    save(client, amount="450", date=date.today().isoformat())

    assert stats_of(client.get("/profile").text)[:2] == ["₹7,289.00", "9"]
