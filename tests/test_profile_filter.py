"""Tests for spec 06: the date filter on /profile."""

import sys
from contextlib import closing
from datetime import date
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

import pytest

from database.db import get_category_totals, get_db, get_recent_expenses
from tests.test_profile import (
    add_expenses,
    categories_of,
    login,
    register,
    rows_of,
    shown,
    stats_of,
)

PRESETS = ["All time", "Last 7 days", "This month", "Last month"]
FROM_ERROR = "Enter a valid From date."
TO_ERROR = "Enter a valid To date."
ORDER_ERROR = "From date must be on or before To date."
EMPTY = "No expenses in this period."
VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
    "meta", "source", "track", "wbr",
}

# (amount, category, date, description). Each amount is a different power of
# two, so a total identifies exactly which expenses were counted.
MARCH = [
    (1, "Bills", "2026-03-09", "day 9"),
    (2, "Food", "2026-03-10", "day 10"),
    (4, "Health", "2026-03-11", "day 11"),
    (8, "Food", "2026-03-19", "day 19"),
    (16, "Transport", "2026-03-20", "day 20"),
    (32, "Shopping", "2026-03-21", "day 21"),
]

# Expenses on both sides of every preset bound when today is 2026-12-25.
AROUND_CHRISTMAS = [
    (2 ** n, "Food", day, day)
    for n, day in enumerate([
        "2026-10-31", "2026-11-01", "2026-11-30", "2026-12-01", "2026-12-18",
        "2026-12-19", "2026-12-25", "2026-12-26", "2026-12-31", "2027-01-01",
    ])
]


class Element:
    def __init__(self, tag, attrs, parents):
        self.tag = tag
        self.attrs = attrs
        self.parents = parents
        self.parts = []

    @property
    def text(self):
        return " ".join("".join(self.parts).split())


class Page(HTMLParser):
    """The elements of a page, in document order, and its visible text."""

    def __init__(self, html):
        super().__init__()
        self.elements = []
        self.stack = []
        self.parts = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = {name: value or "" for name, value in attrs}
        element = Element(tag, attrs, list(self.stack))
        self.elements.append(element)
        if tag not in VOID_TAGS:
            self.stack.append(element)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return

    def handle_data(self, data):
        self.parts.append(data)
        for element in self.stack:
            element.parts.append(data)

    @property
    def text(self):
        return " ".join("".join(self.parts).split())

    def all(self, tag):
        return [element for element in self.elements if element.tag == tag]

    def preset(self, label):
        links = [a for a in self.all("a") if a.text == label]
        assert len(links) == 1, f"expected one {label!r} link"
        return links[0]

    def current_presets(self):
        return [
            label for label in PRESETS
            if self.preset(label).attrs.get("aria-current") == "true"
        ]

    def field(self, name):
        fields = [
            i for i in self.all("input") if i.attrs.get("name") == name
        ]
        assert len(fields) == 1, f"expected one {name!r} input"
        return fields[0]

    def value(self, name):
        return self.field(name).attrs.get("value", "")

    def invalid(self, name):
        return self.field(name).attrs.get("aria-invalid") == "true"

    def alerts(self):
        return [e for e in self.elements if e.attrs.get("role") == "alert"]


def fetch(client, query=None, status=200):
    """Request /profile and return (html, parsed page)."""
    response = client.get("/profile", query_string=query)
    assert response.status_code == status
    return response.text, Page(response.text)


def assert_figures(html, expenses):
    """Check that the stats, categories and table cover exactly these rows.

    The expenses are in insertion order. Totals must be below 1,00,000, where
    Indian and Western digit grouping agree.
    """
    totals = {}
    for amount, category, _, _ in expenses:
        totals[category] = totals.get(category, 0) + amount
    ranked = sorted(totals.items(), key=lambda item: (-item[1], item[0]))

    assert stats_of(html) == [
        f"₹{sum(totals.values()):,.2f}", str(len(expenses)), ranked[0][0],
    ]
    assert categories_of(html) == [
        (name, f"₹{total:,.2f}") for name, total in ranked
    ]
    newest = sorted(reversed(expenses), key=lambda e: e[2], reverse=True)[:10]
    assert rows_of(html) == [
        [shown(day), description, category, f"₹{amount:,.2f}"]
        for amount, category, day, description in newest
    ]


def assert_filtered_empty(html, page):
    assert stats_of(html) == ["₹0.00", "0", "None"]
    assert page.text.count(EMPTY) == 2
    assert categories_of(html) == []
    assert page.all("table") == []
    for leftover in ("No expenses yet.", "Nothing to show yet.", "None yet"):
        assert leftover not in page.text


def assert_error(page, message):
    alerts = page.alerts()
    assert [alert.text for alert in alerts] == [message]
    assert "auth-error" in alerts[0].attrs.get("class", "").split()


def between(expenses, start="0000", end="9999"):
    return [e for e in expenses if start <= e[2] <= end]


@pytest.fixture
def spender(client):
    """A client logged in as a new user who has the March expenses."""
    add_expenses(register(client, "Asha"), *MARCH)
    return client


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


# --- Ranges (FR-1 to FR-4, FR-8, BR-1) ---------------------------------------

def test_range_includes_both_bounds_and_nothing_outside(spender):
    html, page = fetch(spender, {"start": "2026-03-10", "end": "2026-03-20"})

    assert stats_of(html) == ["₹30.00", "4", "Transport"]
    assert categories_of(html) == [
        ("Transport", "₹16.00"), ("Food", "₹10.00"), ("Health", "₹4.00"),
    ]
    assert [row[1] for row in rows_of(html)] == [
        "day 20", "day 19", "day 11", "day 10",
    ]
    assert "Showing 10 Mar 2026 to 20 Mar 2026" in page.text
    assert page.alerts() == []


@pytest.mark.parametrize(
    "query, start, end, label",
    [
        ({"start": "2026-03-20"}, "2026-03-20", "9999",
         "Showing from 20 Mar 2026"),
        ({"start": "2026-03-20", "end": ""}, "2026-03-20", "9999",
         "Showing from 20 Mar 2026"),
        ({"end": "2026-03-10"}, "0000", "2026-03-10",
         "Showing up to 10 Mar 2026"),
        ({"start": "", "end": "2026-03-10"}, "0000", "2026-03-10",
         "Showing up to 10 Mar 2026"),
        (None, "0000", "9999", "Showing all time"),
        ({"start": "", "end": ""}, "0000", "9999", "Showing all time"),
        ({"start": "   ", "end": " \t "}, "0000", "9999", "Showing all time"),
    ],
)
def test_open_ended_and_blank_ranges(spender, query, start, end, label):
    html, page = fetch(spender, query)

    assert_figures(html, between(MARCH, start, end))
    assert label in page.text
    assert page.text.count("Showing") == 1
    assert page.alerts() == []
    assert not page.invalid("start")
    assert not page.invalid("end")


def test_start_equal_to_end_shows_that_one_day(spender):
    html, page = fetch(spender, {"start": "2026-03-10", "end": "2026-03-10"})

    assert_figures(html, between(MARCH, "2026-03-10", "2026-03-10"))
    assert stats_of(html) == ["₹2.00", "1", "Food"]
    assert "Showing 10 Mar 2026 to 10 Mar 2026" in page.text


def test_surrounding_whitespace_is_trimmed(spender):
    html, page = fetch(
        spender, {"start": "  2026-03-10 ", "end": "\t2026-03-20\n"}
    )

    assert_figures(html, between(MARCH, "2026-03-10", "2026-03-20"))
    assert "Showing 10 Mar 2026 to 20 Mar 2026" in page.text
    assert page.alerts() == []


def test_widest_possible_dates_are_accepted(spender):
    html, page = fetch(spender, {"start": "0001-01-01", "end": "9999-12-31"})

    assert_figures(html, MARCH)
    assert page.alerts() == []


def test_order_ties_and_amount_format_hold_within_a_range(client):
    add_expenses(
        register(client, "Asha"),
        (100000, "Other", "2026-04-02", "first"),
        (100000, "Bills", "2026-04-02", "second"),
        (5, "Food", "2026-05-01", "outside"),
    )
    html, _ = fetch(client, {"start": "2026-04-01", "end": "2026-04-30"})

    assert stats_of(html) == ["₹2,00,000.00", "2", "Bills"]
    assert categories_of(html) == [
        ("Bills", "₹1,00,000.00"), ("Other", "₹1,00,000.00"),
    ]
    assert [row[1] for row in rows_of(html)] == ["second", "first"]


def test_table_shows_ten_newest_in_range_and_totals_cover_all(client):
    in_range = [
        (n, "Bills" if n == 1 else "Food", f"2026-05-{n:02}", f"no {n}")
        for n in range(1, 13)
    ]
    add_expenses(
        register(client, "Asha"),
        *in_range,
        (500, "Shopping", "2026-06-01", "newer, outside"),
    )
    html, _ = fetch(client, {"start": "2026-05-01", "end": "2026-05-31"})

    assert [row[1] for row in rows_of(html)] == [
        f"no {n}" for n in range(12, 2, -1)
    ]
    assert stats_of(html) == ["₹78.00", "12", "Food"]
    assert categories_of(html) == [("Food", "₹77.00"), ("Bills", "₹1.00")]


# --- Empty states (FR-10, EC-8) ----------------------------------------------

@pytest.mark.parametrize(
    "query",
    [
        {"start": "2025-01-01", "end": "2025-01-31"},
        {"start": "2027-01-01"},
        {"end": "2025-12-31"},
    ],
)
def test_range_with_no_expenses_shows_filtered_empty_state(spender, query):
    html, page = fetch(spender, query)

    assert_filtered_empty(html, page)
    assert "Recent transactions" in page.text
    assert "Spending by category" in page.text


def test_user_without_expenses_sees_filtered_empty_state(client):
    register(client, "Asha")
    html, page = fetch(client, {"start": "2026-01-01", "end": "2026-12-31"})

    assert_filtered_empty(html, page)


def test_user_without_expenses_keeps_unfiltered_texts_after_an_error(client):
    register(client, "Asha")
    html, page = fetch(client, {"start": "abc"}, status=400)

    assert stats_of(html) == ["₹0.00", "0", "None yet"]
    assert "No expenses yet." in page.text
    assert "Nothing to show yet." in page.text
    assert EMPTY not in page.text


# --- Presets (FR-5, FR-6, BR-2 to BR-6) --------------------------------------

@pytest.mark.parametrize(
    "today, last_seven, this_month, last_month",
    [
        ((2026, 12, 25), ("2026-12-19", "2026-12-25"),
         ("2026-12-01", "2026-12-31"), ("2026-11-01", "2026-11-30")),
        ((2027, 1, 15), ("2027-01-09", "2027-01-15"),
         ("2027-01-01", "2027-01-31"), ("2026-12-01", "2026-12-31")),
        ((2027, 1, 3), ("2026-12-28", "2027-01-03"),
         ("2027-01-01", "2027-01-31"), ("2026-12-01", "2026-12-31")),
        ((2027, 3, 10), ("2027-03-04", "2027-03-10"),
         ("2027-03-01", "2027-03-31"), ("2027-02-01", "2027-02-28")),
        ((2028, 3, 10), ("2028-03-04", "2028-03-10"),
         ("2028-03-01", "2028-03-31"), ("2028-02-01", "2028-02-29")),
        # "This month" ends on the month's own last day, not always the 31st.
        ((2026, 4, 30), ("2026-04-24", "2026-04-30"),
         ("2026-04-01", "2026-04-30"), ("2026-03-01", "2026-03-31")),
        ((2026, 2, 10), ("2026-02-04", "2026-02-10"),
         ("2026-02-01", "2026-02-28"), ("2026-01-01", "2026-01-31")),
        ((2028, 2, 29), ("2028-02-23", "2028-02-29"),
         ("2028-02-01", "2028-02-29"), ("2028-01-01", "2028-01-31")),
        # Today's day number does not exist in the previous month.
        ((2026, 3, 31), ("2026-03-25", "2026-03-31"),
         ("2026-03-01", "2026-03-31"), ("2026-02-01", "2026-02-28")),
    ],
)
def test_preset_links_carry_the_dates_for_today(
    client, set_today, today, last_seven, this_month, last_month
):
    login(client)
    set_today(*today)
    _, page = fetch(client)

    assert page.preset("All time").attrs["href"] == "/profile"
    for label, (start, end) in [
        ("Last 7 days", last_seven),
        ("This month", this_month),
        ("Last month", last_month),
    ]:
        url = urlsplit(page.preset(label).attrs["href"])
        assert url.path == "/profile"
        assert parse_qs(url.query) == {"start": [start], "end": [end]}
    for label in PRESETS:
        assert "li" in [p.tag for p in page.preset(label).parents]


@pytest.mark.parametrize(
    "label, start, end, total, range_text",
    [
        ("All time", "0000", "9999", "₹1,023.00", "Showing all time"),
        ("Last 7 days", "2026-12-19", "2026-12-25", "₹96.00",
         "Showing 19 Dec 2026 to 25 Dec 2026"),
        ("This month", "2026-12-01", "2026-12-31", "₹504.00",
         "Showing 01 Dec 2026 to 31 Dec 2026"),
        ("Last month", "2026-11-01", "2026-11-30", "₹6.00",
         "Showing 01 Nov 2026 to 30 Nov 2026"),
    ],
)
def test_following_a_preset_shows_its_period_and_marks_it(
    client, set_today, label, start, end, total, range_text
):
    add_expenses(register(client, "Asha"), *AROUND_CHRISTMAS)
    set_today(2026, 12, 25)
    # Start from a filtered page, so "All time" has a filter to remove.
    _, page = fetch(client, {"start": "2026-10-31", "end": "2026-10-31"})

    response = client.get(page.preset(label).attrs["href"])
    assert response.status_code == 200
    html = response.text
    page = Page(html)

    assert stats_of(html)[0] == total
    assert_figures(html, between(AROUND_CHRISTMAS, start, end))
    assert range_text in page.text
    assert page.current_presets() == [label]


def test_preset_with_no_expenses_shows_filtered_empty_state(
    spender, set_today
):
    set_today(2026, 12, 25)
    _, page = fetch(spender)
    response = spender.get(page.preset("Last month").attrs["href"])

    assert response.status_code == 200
    page = Page(response.text)
    assert_filtered_empty(response.text, page)
    assert page.current_presets() == ["Last month"]


@pytest.mark.parametrize(
    "query, current",
    [
        (None, ["All time"]),
        ({"start": "", "end": ""}, ["All time"]),
        # Typed dates that equal a preset mark it.
        ({"start": "2026-12-01", "end": "2026-12-31"}, ["This month"]),
        # A custom range, or only one matching bound, marks nothing.
        ({"start": "2025-01-01", "end": "2025-01-31"}, []),
        ({"start": "2026-12-01"}, []),
        ({"end": "2026-12-31"}, []),
        ({"start": "2026-12-01", "end": "2026-12-25"}, []),
        ({"start": "2026-11-02", "end": "2026-11-30"}, []),
    ],
)
def test_only_a_preset_with_both_bounds_is_current(
    client, set_today, query, current
):
    login(client)
    set_today(2026, 12, 25)
    _, page = fetch(client, query)

    assert page.current_presets() == current


def test_bookmarked_preset_keeps_its_dates(client, set_today):
    add_expenses(register(client, "Asha"), *AROUND_CHRISTMAS)
    set_today(2026, 12, 25)
    _, page = fetch(client)
    bookmark = page.preset("Last month").attrs["href"]

    set_today(2027, 1, 15)
    response = client.get(bookmark)

    assert response.status_code == 200
    page = Page(response.text)
    assert stats_of(response.text)[:2] == ["₹6.00", "2"]
    assert "Showing 01 Nov 2026 to 30 Nov 2026" in page.text
    assert page.current_presets() == []


# --- Validation (FR-7, section 12, EC-3, EC-4, EC-9, EC-10) ------------------

INVALID_DATES = [
    "2026-02-30",
    "2027-02-29",
    "2026-13-01",
    "0000-01-01",
    "20261225",
    "2026-W52-5",
    "2026-3-10",
    "2026-03-10T00:00:00",
    "25/12/2026",
    "abc",
    "２０２６-０３-１０",
    "2026-03-10' OR '1'='1",
    "'; DROP TABLE expenses; --",
    "9" * 5000,
]


@pytest.mark.parametrize(
    "field, other, message",
    [("start", "end", FROM_ERROR), ("end", "start", TO_ERROR)],
)
@pytest.mark.parametrize("value", INVALID_DATES)
def test_invalid_date_is_rejected_with_all_time_figures(
    spender, field, other, message, value
):
    # The other field is valid and would narrow the figures if applied.
    valid = "2026-03-10"
    html, page = fetch(spender, {field: value, other: valid}, status=400)

    assert_error(page, message)
    assert_figures(html, MARCH)
    assert "Showing all time" in page.text
    assert page.current_presets() == ["All time"]
    assert page.invalid(field)
    assert not page.invalid(other)
    assert page.value(field) == value
    assert page.value(other) == valid
    with closing(get_db()) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM expenses WHERE description LIKE 'day %'"
        ).fetchone()[0]
    assert count == len(MARCH)


def test_two_invalid_dates_report_only_the_from_message(spender):
    html, page = fetch(
        spender, {"start": "abc", "end": "2026-02-30"}, status=400
    )

    assert_error(page, FROM_ERROR)
    assert TO_ERROR not in page.text
    assert page.invalid("start")
    assert page.value("start") == "abc"
    assert page.value("end") == "2026-02-30"
    assert_figures(html, MARCH)


def test_start_after_end_marks_both_fields(spender):
    query = {"start": "2026-03-20", "end": "2026-03-10"}
    html, page = fetch(spender, query, status=400)

    assert_error(page, ORDER_ERROR)
    assert page.invalid("start")
    assert page.invalid("end")
    assert page.value("start") == "2026-03-20"
    assert page.value("end") == "2026-03-10"
    assert_figures(html, MARCH)
    assert "Showing all time" in page.text
    assert page.current_presets() == ["All time"]


@pytest.mark.parametrize(
    "query, fields",
    [
        ({"start": "abc"}, ["start"]),
        ({"end": "abc"}, ["end"]),
        ({"start": "2026-03-20", "end": "2026-03-10"}, ["start", "end"]),
    ],
)
def test_invalid_inputs_are_described_by_the_error(spender, query, fields):
    _, page = fetch(spender, query, status=400)
    error_id = page.alerts()[0].attrs.get("id")

    assert error_id
    for name in fields:
        described_by = page.field(name).attrs.get("aria-describedby", "")
        assert error_id in described_by.split()


@pytest.mark.parametrize("field", ["start", "end"])
@pytest.mark.parametrize(
    "payload",
    ['"><script>alert(1)</script>', "<b>bold</b>", "' onfocus='alert(1)"],
)
def test_html_in_a_parameter_is_escaped(spender, field, payload):
    html, page = fetch(spender, {field: payload}, status=400)

    assert payload not in html
    assert page.value(field) == payload
    assert "onfocus" not in page.field(field).attrs


@pytest.mark.parametrize(
    "query, status, start",
    [
        ("start=2026-03-20&start=abc", 200, "2026-03-20"),
        ("start=abc&start=2026-03-20", 400, "0000"),
        ("start=2026-03-20&start=2026-03-09", 200, "2026-03-20"),
    ],
)
def test_first_value_of_a_repeated_start_is_used(
    spender, query, status, start
):
    html, _ = fetch(spender, query, status=status)

    assert_figures(html, between(MARCH, start=start))


@pytest.mark.parametrize(
    "query, status, end",
    [
        ("end=2026-03-10&end=abc", 200, "2026-03-10"),
        ("end=abc&end=2026-03-10", 400, "9999"),
        ("end=2026-03-10&end=2026-03-21", 200, "2026-03-10"),
    ],
)
def test_first_value_of_a_repeated_end_is_used(spender, query, status, end):
    html, _ = fetch(spender, query, status=status)

    assert_figures(html, between(MARCH, end=end))


# --- Filter card (section 13, FR-11) -----------------------------------------

def test_filter_form_is_a_get_form_with_labelled_date_inputs(spender):
    _, page = fetch(spender)
    start, end = page.field("start"), page.field("end")
    forms = [p for p in start.parents if p.tag == "form"]

    assert len(forms) == 1
    form = forms[0]
    assert form in end.parents
    assert form.attrs.get("method", "get").lower() == "get"
    assert form.attrs.get("action") == "/profile"
    assert "data-single-submit" not in form.attrs

    inside = [e for e in page.elements if form in e.parents]
    assert not [e for e in inside if e.attrs.get("name") == "csrf_token"]
    assert not [e for e in inside if "data-single-submit" in e.attrs]
    buttons = [e for e in inside if e.tag == "button"]
    assert [b.text for b in buttons] == ["Apply"]
    assert "btn-primary" in buttons[0].attrs.get("class", "").split()
    assert buttons[0].attrs.get("type", "submit") == "submit"

    for field, text in [(start, "From"), (end, "To")]:
        assert field.attrs.get("type") == "date"
        labels = [
            label for label in page.all("label")
            if label in field.parents
            or (field.attrs.get("id")
                and label.attrs.get("for") == field.attrs["id"])
        ]
        assert [label.text for label in labels] == [text]


def test_filter_card_parts_are_in_order_above_the_stats(spender):
    _, page = fetch(spender, {"start": "abc"}, status=400)
    elements = page.elements

    def position(tag, text):
        matches = [e for e in page.all(tag) if e.text == text]
        assert len(matches) == 1, f"expected one <{tag}> with {text!r}"
        return elements.index(matches[0])

    heading = position("h2", "Filter by date")
    assert "profile-heading" in elements[heading].attrs["class"].split()
    applied = max(
        i for i, e in enumerate(elements) if e.text.startswith("Showing")
    )
    order = [
        position("h1", "Asha"),
        heading,
        *[elements.index(page.preset(label)) for label in PRESETS],
        elements.index(page.alerts()[0]),
        elements.index(page.field("start")),
        elements.index(page.field("end")),
        position("button", "Apply"),
        applied,
        position("dt", "Total spent"),
    ]
    assert order == sorted(order)


@pytest.mark.parametrize(
    "start, end",
    [
        ("2026-03-10", "2026-03-20"),
        ("2026-03-10", ""),
        ("", "2026-03-20"),
        ("", ""),
    ],
)
def test_form_keeps_the_submitted_dates(spender, start, end):
    _, page = fetch(spender, {"start": start, "end": end})

    assert page.value("start") == start
    assert page.value("end") == end


# --- Access control (section 9, section 10, EC-11) ---------------------------

@pytest.mark.parametrize(
    "query",
    [
        "start=2026-12-01",
        "start=2026-12-01&end=2026-12-31",
        "start=abc",
        "start=2026-03-20&end=2026-03-10",
    ],
)
def test_visitor_with_a_range_is_redirected_to_login(client, query):
    response = client.get(f"/profile?{query}")

    assert response.status_code == 302
    assert response.headers["Location"] == "/login"


def test_range_is_not_remembered_through_login(client):
    client.get("/profile?start=2026-12-01")
    response = client.post(
        "/login", data={"email": "demo@spendly.com", "password": "demo123"}
    )

    assert response.status_code == 302
    assert response.headers["Location"] == "/profile"


def test_ended_session_with_a_range_is_redirected_to_login(spender):
    with spender.session_transaction() as session:
        session.clear()
    response = spender.get("/profile?start=2026-03-10")

    assert response.status_code == 302
    assert response.headers["Location"] == "/login"


def test_each_user_sees_only_their_own_expenses_in_a_range(app):
    asha, ravi = app.test_client(), app.test_client()
    asha_id = register(asha, "Asha")
    ravi_id = register(ravi, "Ravi", "ravi@example.com")
    add_expenses(asha_id, (100, "Bills", "2026-03-15", "Rent"))
    add_expenses(ravi_id, (250, "Food", "2026-03-15", "Lunch"))

    for client, other_id, category, amount, description in [
        (asha, ravi_id, "Bills", "₹100.00", "Rent"),
        (ravi, asha_id, "Food", "₹250.00", "Lunch"),
    ]:
        for query in (
            {"start": "2026-03-01", "end": "2026-03-31"},
            {"start": "2026-03-01", "user_id": other_id},
            {"end": "2026-03-31", "user_id": other_id},
        ):
            html, _ = fetch(client, query)
            assert stats_of(html) == [amount, "1", category]
            assert categories_of(html) == [(category, amount)]
            assert rows_of(html) == [
                ["15 Mar 2026", description, category, amount]
            ]


@pytest.mark.parametrize(
    "query, status", [({"start": "2026-03-10"}, 200), ({"start": "x"}, 400)]
)
def test_filtered_and_error_pages_are_not_cached(spender, query, status):
    response = spender.get("/profile", query_string=query)

    assert response.status_code == status
    assert response.headers["Cache-Control"] == "no-store"


def test_filtering_logs_no_amounts_descriptions_or_emails(client, caplog):
    add_expenses(
        register(client, "Asha"),
        (31337.25, "Health", "2026-03-10", "Private clinic visit"),
    )
    caplog.set_level("DEBUG")
    caplog.clear()

    for query, status in [
        ({"start": "2026-03-01", "end": "2026-03-31"}, 200),
        ({"start": "2027-01-01"}, 200),
        ({"start": "abc"}, 400),
        ({"start": "2026-03-20", "end": "2026-03-10"}, 400),
    ]:
        fetch(client, query, status=status)

    for private in (
        "31337", "31,337", "Private clinic visit", "asha@example.com",
    ):
        assert private not in caplog.text


def test_failed_database_read_returns_500(app, spender, monkeypatch):
    monkeypatch.setitem(app.config, "PROPAGATE_EXCEPTIONS", False)
    with closing(get_db()) as conn, conn:
        conn.execute("DROP TABLE expenses")

    response = spender.get("/profile?start=2026-03-10")

    assert response.status_code == 500


# --- Database functions (section 11) -----------------------------------------

@pytest.mark.parametrize(
    "bounds, start, end",
    [
        ({}, "0000", "9999"),
        ({"start": None, "end": None}, "0000", "9999"),
        ({"start": "2026-03-11"}, "2026-03-11", "9999"),
        ({"end": "2026-03-11"}, "0000", "2026-03-11"),
        ({"start": "2026-03-10", "end": "2026-03-20"},
         "2026-03-10", "2026-03-20"),
    ],
)
def test_expense_queries_apply_the_optional_range(
    client, bounds, start, end
):
    user_id = register(client, "Asha")
    add_expenses(user_id, *MARCH)
    expected = between(MARCH, start, end)

    totals = get_category_totals(user_id, **bounds)
    recent = get_recent_expenses(user_id, **bounds)

    assert sum(row["total"] for row in totals) == sum(e[0] for e in expected)
    assert sum(row["count"] for row in totals) == len(expected)
    assert [row["description"] for row in recent] == [
        e[3] for e in reversed(expected)
    ]


def test_recent_expenses_limit_applies_within_the_range(client):
    user_id = register(client, "Asha")
    add_expenses(user_id, *MARCH)

    recent = get_recent_expenses(user_id, limit=2, end="2026-03-19")

    assert [row["description"] for row in recent] == ["day 19", "day 11"]
