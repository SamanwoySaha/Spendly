"""Tests for spec 09: delete expense."""

import logging
import re
from contextlib import closing
from pathlib import Path
from urllib.parse import urlencode

import pytest

from database import db
from database.db import get_db
from tests.test_add_expense import (
    EXPIRED,
    flashes,
    form,
    token_from,
    user_id,
    with_class,
)
from tests.test_edit_expense import (
    MARCH_2025,
    add,
    all_rows,
    assert_not_found,
    back_link,
    edit_links,
    expense_id,
    row_of,
    run_sql,
    split,
)
from tests.test_profile import (
    HEX_COLOUR,
    categories_of,
    register,
    rows_of,
    stats_of,
)
from tests.test_profile_filter import Page

ROOT = Path(__file__).resolve().parent.parent
DELETED = "Expense deleted."
FILTERED = "/profile?start=2025-03-01&end=2025-03-31"
MAX_ID = "9223372036854775807"


def url(expense_id, query=None):
    path = f"/expenses/{expense_id}/delete"
    return f"{path}?{urlencode(query)}" if query else path


def delete_links(page):
    return [a for a in page.all("a") if a.text == "Delete"]


def delete_form(page, expense_id):
    """Return the form that posts to this expense's delete address."""
    forms = [
        f
        for f in page.all("form")
        if split(f.attrs.get("action", ""))[0] == url(expense_id)
    ]
    assert len(forms) == 1, "expected one delete form"
    return forms[0]


def token_in(page, expense_id):
    """Return the CSRF token held by the delete form."""
    delete = delete_form(page, expense_id)
    tokens = [
        e
        for e in page.all("input")
        if e.attrs.get("name") == "csrf_token" and delete in e.parents
    ]
    assert len(tokens) == 1
    assert tokens[0].attrs.get("value")
    return tokens[0].attrs["value"]


def details(page):
    """Return the terms and values of the description list."""
    lists = page.all("dl")
    assert len(lists) == 1
    terms = [e.text for e in page.all("dt") if lists[0] in e.parents]
    values = [e.text for e in page.all("dd") if lists[0] in e.parents]
    return terms, values


def open_page(client, expense_id, query=None):
    response = client.get(url(expense_id, query))
    assert response.status_code == 200
    return Page(response.text)


def confirm(client, expense_id, query=None, data=None):
    """Post a deletion that must be accepted and return the response."""
    response = client.post(url(expense_id, query), data=data)
    assert response.status_code == 302
    assert split(response.headers["Location"])[0] == "/profile"
    return response


def without(rows, expense_id):
    return [row for row in rows if row[0] != expense_id]


def all_users():
    with closing(get_db()) as conn:
        return [tuple(row) for row in conn.execute("SELECT * FROM users ORDER BY id")]


def css_rules(name):
    """Return (selector, body) for each rule in a stylesheet."""
    styles = (ROOT / "static" / "css" / name).read_text()
    styles = re.sub(r"/\*.*?\*/", "", styles, flags=re.S)
    return re.findall(r"([^{}]+)\{([^{}]*)\}", styles)


# --- Link on the profile table (T-1, T-2, FR-1, section 13, EC-14) -----------


def test_every_profile_row_has_a_delete_link_after_edit(client, user_id):
    oldest = add(user_id, 30, "Food", "2025-03-08", None)
    groceries = add(user_id, 450, "Food", "2025-03-10", "Groceries")
    water = add(user_id, 100, "Bills", "2025-03-09", "Water")

    html = client.get("/profile").text
    page = Page(html)

    links = delete_links(page)
    assert [(a.attrs.get("href"), a.attrs.get("aria-label")) for a in links] == [
        (url(groceries), "Delete Groceries, 10 Mar 2025"),
        (url(water), "Delete Water, 09 Mar 2025"),
        (url(oldest), "Delete Food, 08 Mar 2025"),
    ]
    assert html.count('<td class="profile-actions">') == 3
    cells = with_class(page, "profile-actions")
    assert len(cells) == 3
    for cell, edit, delete in zip(cells, edit_links(page), links):
        assert cell in edit.parents
        assert cell in delete.parents
        assert cell.text == "Edit Delete"
        assert "profile-delete" in delete.attrs.get("class", "").split()
    for tag in ("form", "button"):
        assert not [e for e in page.all(tag) if set(cells) & set(e.parents)]
    headers = page.all("th")
    assert len(headers) == 5
    assert headers[-1].text == "Actions"


def test_profile_without_expenses_has_no_table_or_delete_link(client, user_id):
    for query in (None, MARCH_2025):
        response = client.get("/profile", query_string=query)

        assert response.status_code == 200
        page = Page(response.text)
        assert page.all("table") == []
        assert delete_links(page) == []


def test_delete_link_is_styled_as_specified():
    rules = css_rules("profile.css")

    assert any(
        ".profile-delete" in selector
        and re.search(r"(?<![-\w])color:\s*var\(--danger\)", body)
        for selector, body in rules
    )
    assert any(
        (".profile-delete" in selector or ".profile-actions" in selector)
        and "0.75rem" in body
        for selector, body in rules
    )


# --- The confirmation page (T-3, T-4, FR-2, section 13, EC-13, EC-14) --------


def test_confirmation_page_shows_the_expense(client, expense_id):
    response = client.get(url(expense_id))

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    page = Page(response.text)
    assert details(page) == (
        ["Amount", "Category", "Date", "Description"],
        ["₹450.00", "Food", "10 Mar 2025", "Groceries"],
    )
    assert [t.text for t in page.all("title")] == ["Delete expense — Spendly"]
    assert [h.text for h in page.all("h1")] == ["Delete this expense?"]
    assert "This cannot be undone." in page.text
    assert 'href="/static/css/delete_expense.css"' in response.text
    for name in (
        "auth-section",
        "auth-container",
        "auth-header",
        "auth-card",
        "auth-switch",
    ):
        assert with_class(page, name), f"no element with class {name}"

    delete = delete_form(page, expense_id)
    assert delete.attrs.get("method", "").upper() == "POST"
    assert delete.attrs.get("action") == url(expense_id)
    assert "data-single-submit" in delete.attrs
    fields = [
        e.attrs.get("name")
        for e in page.elements
        if e.tag in ("input", "select", "textarea") and delete in e.parents
    ]
    assert fields == ["csrf_token"]
    token_in(page, expense_id)

    buttons = [b for b in page.all("button") if delete in b.parents]
    assert [b.text for b in buttons] == ["Delete expense"]
    classes = buttons[0].attrs.get("class", "").split()
    assert "btn-submit" in classes
    assert "btn-delete" in classes
    assert "autofocus" not in buttons[0].attrs

    assert back_link(page) == "/profile"
    link = [a for a in page.all("a") if a.text == "Back to profile"][0]
    card = with_class(page, "auth-card")[0]
    assert card not in link.parents
    assert page.elements.index(link) > page.elements.index(card)
    assert with_class(page, "auth-switch")[0] in link.parents


@pytest.mark.parametrize("description", [None, ""], ids=["null", "empty"])
def test_missing_description_is_shown_as_a_dash(client, user_id, description):
    expense = add(user_id, description=description)

    page = open_page(client, expense)

    assert details(page)[1] == ["₹450.00", "Food", "10 Mar 2025", "—"]


@pytest.mark.parametrize(
    "description",
    [
        "\"><script>alert('x')</script>",
        'Tom\'s "special" <b>lunch</b> & tea',
        "' onfocus='alert(1)",
        "चाय 😀",
    ],
)
def test_description_is_escaped_on_the_page_and_in_the_link(
    client, user_id, description
):
    expense = add(user_id, description=description)

    response = client.get(url(expense))

    assert response.status_code == 200
    assert details(Page(response.text))[1][3] == description
    assert "<script>alert" not in response.text
    assert "<b>lunch</b>" not in response.text

    html = client.get("/profile").text
    assert "<script>alert" not in html
    assert "<b>lunch</b>" not in html
    links = delete_links(Page(html))
    assert [a.attrs.get("aria-label") for a in links] == [
        f"Delete {description}, 10 Mar 2025",
    ]
    assert "onfocus" not in links[0].attrs


@pytest.mark.parametrize(
    "amount, category, day, shown_amount, shown_day",
    [
        (9999999.99, "Other", "2000-01-01", "₹99,99,999.99", "01 Jan 2000"),
        (0.01, "Travel", "2099-12-31", "₹0.01", "31 Dec 2099"),
    ],
    ids=["large-and-old", "small-future-unlisted-category"],
)
def test_any_own_expense_can_be_deleted(
    client, user_id, amount, category, day, shown_amount, shown_day
):
    expense = add(user_id, amount, category, day)

    page = open_page(client, expense)
    assert details(page)[1] == [shown_amount, category, shown_day, "Groceries"]

    confirm(client, expense)
    assert expense not in [row[0] for row in all_rows()]


def selector_matches(selector, element):
    """Whether a :focus-visible selector applies to this element when focused.

    Covers lists, descendant and child combinators, tags, classes, IDs,
    attributes, :is() and :where().
    """
    group = re.search(r":(?:is|where)\(([^()]*)\)", selector)
    if group:
        return any(
            selector_matches(
                selector[: group.start()] + option.strip() + selector[group.end() :],
                element,
            )
            for option in group[1].split(",")
        )
    if "," in selector:
        return any(selector_matches(part, element) for part in selector.split(","))

    def compound_matches(compound, node):
        pattern = r"""\*|[.#]?[\w-]+|\[[\w-]+(?:=["']?[\w-]+["']?)?\]|:focus-visible"""
        parts = re.findall(pattern, compound)
        if "".join(parts) != compound:
            return False
        for part in parts:
            if part.startswith("."):
                found = part[1:] in node.attrs.get("class", "").split()
            elif part.startswith("#"):
                found = node.attrs.get("id") == part[1:]
            elif part.startswith("["):
                name, _, value = part[1:-1].partition("=")
                found = name in node.attrs and (
                    not value or node.attrs[name] == value.strip("\"'")
                )
            else:
                found = part in ("*", ":focus-visible", node.tag)
            if not found:
                return False
        return True

    def chain_matches(tokens, node, ancestors):
        if not compound_matches(tokens[-1], node):
            return False
        rest = tokens[:-1]
        if not rest:
            return True
        if rest[-1] == ">":
            return bool(ancestors) and chain_matches(
                rest[:-1], ancestors[-1], ancestors[:-1]
            )
        return any(
            chain_matches(rest, ancestor, ancestors[:index])
            for index, ancestor in enumerate(ancestors)
        )

    tokens = selector.replace(">", " > ").split()
    return ":focus-visible" in tokens[-1] and chain_matches(
        tokens, element, element.parents
    )


def test_confirmation_page_styles_follow_the_spec(client, expense_id):
    rules = css_rules("delete_expense.css")

    assert any(
        ".btn-delete" in selector
        and ":hover" not in selector
        and re.search(r"background(-color)?:\s*var\(--danger\)", body)
        for selector, body in rules
    )
    assert any(
        ".btn-delete" in selector
        and ":hover" in selector
        and re.search(r"background(-color)?:\s*var\(--ink\)", body)
        for selector, body in rules
    )
    assert any(re.search(r"overflow-wrap:\s*anywhere", body) for _, body in rules)
    page = open_page(client, expense_id)
    outlined = [
        selector.strip()
        for selector, body in rules
        if re.search(r"(?<![-\w])outline:\s*2px solid var\(--accent\)\s*(;|!|$)", body)
    ]
    targets = [b for b in page.all("button") if b.text == "Delete expense"]
    targets += [a for a in page.all("a") if a.text == "Back to profile"]
    assert len(targets) == 2
    for target in targets:
        assert any(
            selector_matches(selector, target) for selector in outlined
        ), f"no focus outline for {target.text!r}"


def test_confirmation_page_uses_no_hex_colours_inline_styles_or_safe_filter():
    template = (ROOT / "templates" / "delete_expense.html").read_text()
    styles = (ROOT / "static" / "css" / "delete_expense.css").read_text()

    assert re.search(r"""{%\s*extends\s+["']base\.html["']""", template)
    assert not HEX_COLOUR.search(styles)
    # Numeric entities such as &#8212; are not colours.
    assert not HEX_COLOUR.search(re.sub(r"&#\w+;", "", template))
    assert "style=" not in template
    assert "<style" not in template
    assert not re.search(r"\|\s*safe\b", template)


# --- Reading deletes nothing (T-5, FR-3, US-1) -------------------------------


def test_get_and_head_never_delete(client, expense_id):
    token = token_in(open_page(client, expense_id), expense_id)
    before = all_rows()

    for method in ("GET", "HEAD"):
        for query in (None, {"csrf_token": token}):
            response = client.open(url(expense_id, query), method=method)

            assert response.status_code == 200
            assert all_rows() == before


def test_reloading_and_going_back_to_the_profile_deletes_nothing(client, expense_id):
    before = all_rows()

    open_page(client, expense_id)
    page = open_page(client, expense_id)
    response = client.get(back_link(page))

    assert response.status_code == 200
    assert flashes(Page(response.text)) == []
    assert all_rows() == before


# --- Deleting (T-6, T-7, FR-4, BR-1, BR-2, EC-5) -----------------------------


def test_confirming_deletes_only_that_expense(client, user_id, expense_id):
    add(user_id, 100, "Bills", "2025-03-01", "Water")
    add(user_id, 450, "Food", "2025-03-10", "Groceries")
    other_id = db.create_user("Ravi", "ravi@example.com", "s3cret-pass")
    add(other_id)
    before = all_rows()
    users = all_users()

    response = confirm(client, expense_id)

    assert response.headers["Location"] == "/profile"
    assert response.headers["Cache-Control"] == "no-store"
    assert all_rows() == without(before, expense_id)
    assert all_users() == users


def test_id_and_user_id_in_the_form_are_ignored(client, user_id, expense_id):
    own_other = add(user_id, description="Other")
    other_id = db.create_user("Ravi", "ravi@example.com", "s3cret-pass")
    theirs = add(other_id, description="Ravi lunch")
    spare = add(user_id, description="Spare")

    for target, named in ((expense_id, own_other), (spare, theirs)):
        before = all_rows()

        confirm(client, target, data={"id": str(named), "user_id": str(other_id)})

        assert all_rows() == without(before, target)


def test_expense_edited_meanwhile_is_still_deleted(client, expense_id):
    open_page(client, expense_id)
    run_sql(
        "UPDATE expenses SET amount = ?, description = ? WHERE id = ?",
        (999, "Changed elsewhere", expense_id),
    )
    before = all_rows()

    confirm(client, expense_id)

    assert all_rows() == without(before, expense_id)


# --- Message and totals (T-8 to T-10, FR-5, EC-7, EC-10 to EC-12) ------------


def test_message_shows_once_and_totals_leave_the_expense_out(
    client, user_id, expense_id
):
    add(user_id, 100, "Bills", "2025-03-01", "Water")
    html = client.get("/profile").text
    assert stats_of(html) == ["₹550.00", "2", "Food"]

    confirm(client, expense_id)
    remaining = all_rows()
    first = client.get("/profile")

    assert first.status_code == 200
    page = Page(first.text)
    assert flashes(page) == [DELETED]
    assert page.text.count(DELETED) == 1
    message = with_class(page, "flash-message")[0]
    assert page.elements.index(message) < page.elements.index(page.all("h1")[0])
    assert stats_of(first.text) == ["₹100.00", "1", "Bills"]
    assert categories_of(first.text) == [("Bills", "₹100.00")]
    assert rows_of(first.text) == [["01 Mar 2025", "Water", "Bills", "₹100.00"]]

    second = client.get("/profile")

    assert flashes(Page(second.text)) == []
    assert DELETED not in second.text
    assert stats_of(second.text) == ["₹100.00", "1", "Bills"]
    assert all_rows() == remaining


def test_deleting_the_only_expense_shows_the_empty_profile(client, expense_id):
    response = confirm(client, expense_id)

    html = client.get(response.headers["Location"]).text
    page = Page(html)
    assert flashes(page) == [DELETED]
    assert "No expenses yet." in page.text
    assert stats_of(html)[:2] == ["₹0.00", "0"]
    assert page.all("table") == []
    assert delete_links(page) == []


def test_deleting_the_only_expense_in_a_filter_keeps_the_filter(
    client, user_id, expense_id
):
    add(user_id, 100, "Bills", "2025-04-15", "Water")

    response = confirm(client, expense_id, MARCH_2025)

    assert response.headers["Location"] == FILTERED
    page = Page(client.get(response.headers["Location"]).text)
    assert flashes(page) == [DELETED]
    assert "No expenses in this period." in page.text
    assert "No expenses yet." not in page.text
    assert page.all("table") == []
    assert delete_links(page) == []


def test_next_older_expense_moves_into_the_table(client, user_id):
    ids = {
        day: add(user_id, day, "Food", f"2025-03-{day:02}", f"day {day}")
        for day in range(1, 12)
    }
    html = client.get("/profile").text
    assert [row[1] for row in rows_of(html)] == [
        f"day {day}" for day in range(11, 1, -1)
    ]

    confirm(client, ids[5])

    html = client.get("/profile").text
    assert [row[1] for row in rows_of(html)] == [
        f"day {day}" for day in (11, 10, 9, 8, 7, 6, 4, 3, 2, 1)
    ]


# --- Keeping the date range (T-11 to T-13, FR-6, FR-7, BR-6, EC-15, EC-16) ---


@pytest.mark.parametrize(
    "query, status, carried",
    [
        (MARCH_2025, 200, MARCH_2025),
        ({"start": "2025-03-01"}, 200, {"start": "2025-03-01"}),
        ({"end": "2025-03-31"}, 200, {"end": "2025-03-31"}),
        (None, 200, {}),
        ({"start": "", "end": ""}, 200, {}),
        ({"start": " 2025-03-01 ", "end": "\t2025-03-31 "}, 200, MARCH_2025),
        ({"start": "2025-02-30"}, 400, {}),
        ({"start": "2025-03-31", "end": "2025-03-01"}, 400, {}),
        ({"start": "2025-03-01", "end": "abc"}, 400, {}),
    ],
)
def test_delete_links_carry_the_applied_dates(
    client, expense_id, query, status, carried
):
    response = client.get("/profile", query_string=query)

    assert response.status_code == status
    links = delete_links(Page(response.text))
    assert [split(a.attrs["href"]) for a in links] == [(url(expense_id), carried)]


@pytest.mark.parametrize(
    "query, carried",
    [
        (MARCH_2025, MARCH_2025),
        ({"start": "2025-03-01"}, {"start": "2025-03-01"}),
        ({"end": "2025-03-31"}, {"end": "2025-03-31"}),
        ({"start": "", "end": "2025-03-31"}, {"end": "2025-03-31"}),
        ({"start": " 2025-03-01 ", "end": "\t2025-03-31 "}, MARCH_2025),
    ],
)
def test_valid_dates_are_kept_by_the_form_link_and_redirect(
    client, expense_id, query, carried
):
    page = open_page(client, expense_id, query)

    action = delete_form(page, expense_id).attrs["action"]
    assert split(action) == (url(expense_id), carried)
    assert split(back_link(page)) == ("/profile", carried)

    response = confirm(client, expense_id, query)
    assert split(response.headers["Location"]) == ("/profile", carried)


def test_deleting_from_a_filtered_profile_returns_to_it(client, user_id, expense_id):
    add(user_id, 100, "Bills", "2025-03-01", "Water")
    before = all_rows()
    link = delete_links(Page(client.get(FILTERED).text))[0].attrs["href"]

    page = Page(client.get(link).text)
    assert back_link(page) == FILTERED
    assert client.get(back_link(page)).status_code == 200
    assert all_rows() == before

    response = client.post(delete_form(page, expense_id).attrs["action"])

    assert response.status_code == 302
    assert response.headers["Location"] == FILTERED
    html = client.get(response.headers["Location"]).text
    assert flashes(Page(html)) == [DELETED]
    assert stats_of(html) == ["₹100.00", "1", "Bills"]
    assert all_rows() == without(before, expense_id)


@pytest.mark.parametrize(
    "query",
    [
        {"start": "2025-02-30"},
        {"start": "2025-03-31", "end": "2025-03-01"},
        {"start": "https://example.com"},
        {"start": "", "end": ""},
        {"start": "2025-03-01", "end": "'; DROP TABLE expenses; --"},
        {"next": "https://example.com"},
    ],
    ids=["no-such-day", "reversed", "url", "blank", "one-invalid", "return-to"],
)
def test_invalid_or_blank_dates_are_dropped(client, expense_id, query):
    before = all_rows()

    page = open_page(client, expense_id, query)

    assert delete_form(page, expense_id).attrs.get("action") == url(expense_id)
    assert back_link(page) == "/profile"

    response = confirm(client, expense_id, query)
    assert response.headers["Location"] == "/profile"
    assert all_rows() == without(before, expense_id)


# --- Ownership and missing records (T-14 to T-16, FR-8, BR-5, EC-1 to EC-4) --


def test_another_users_expense_looks_like_a_missing_one(app):
    asha, ravi = app.test_client(), app.test_client()
    register(asha, "Asha")
    ravi_id = register(ravi, "Ravi", "ravi@example.com")
    theirs = add(ravi_id, description="Ravi private lunch")
    before = all_rows()

    for method in ("GET", "POST"):
        for query in (None, MARCH_2025):
            foreign = asha.open(url(theirs, query), method=method)
            missing = asha.open(url(999999, query), method=method)

            assert_not_found(foreign)
            assert_not_found(missing)
            assert foreign.data == missing.data
            assert "Ravi private lunch" not in foreign.text
    assert all_rows() == before


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_missing_or_malformed_id_is_404(client, expense_id, method):
    before = all_rows()

    for bad_id in (
        "0",
        "999999",
        MAX_ID,
        "-1",
        "abc",
        "1.5",
        "9223372036854775808",
    ):
        response = client.open(url(bad_id), method=method)

        assert_not_found(response)
        assert all_rows() == before


def test_confirming_twice_deletes_once_then_gives_404(client, user_id, expense_id):
    add(user_id, description="Groceries")
    before = all_rows()

    confirm(client, expense_id)
    second = client.post(url(expense_id))

    assert_not_found(second)
    assert all_rows() == without(before, expense_id)
    page = Page(client.get("/profile").text)
    assert flashes(page) == [DELETED]


def test_confirming_an_expense_deleted_in_another_tab_is_404(client, expense_id):
    open_page(client, expense_id)
    run_sql("DELETE FROM expenses WHERE id = ?", (expense_id,))
    before = all_rows()

    response = client.post(url(expense_id))

    assert_not_found(response)
    assert all_rows() == before
    assert flashes(Page(client.get("/profile").text)) == []
    assert_not_found(client.get(url(expense_id)))


# --- Visitors (T-17, FR-9, section 9) ----------------------------------------


def test_visitor_is_redirected_to_login_and_nothing_is_deleted(client):
    before = all_rows()
    real = before[0][0]

    for method in ("GET", "POST"):
        for expense in (real, 1, 999999):
            for query in (None, MARCH_2025):
                response = client.open(url(expense, query), method=method)

                assert response.status_code == 302
                assert response.headers["Location"] == "/login"
    assert all_rows() == before


def test_visitor_post_checks_the_token_before_the_login(app, client, monkeypatch):
    monkeypatch.setitem(app.config, "CSRF_ENABLED", True)
    token = token_from(client, "/login")
    before = all_rows()

    for expense in (before[0][0], 999999):
        rejected = client.post(url(expense))
        assert rejected.status_code == 400
        assert EXPIRED in Page(rejected.text).text

        redirected = client.post(url(expense), data={"csrf_token": token})
        assert redirected.status_code == 302
        assert redirected.headers["Location"] == "/login"
    assert all_rows() == before


def test_malformed_id_is_404_for_a_visitor_too(client):
    for bad_id in ("-1", "abc", "1.5", "9223372036854775808"):
        assert client.get(url(bad_id)).status_code == 404


# --- CSRF (T-18, FR-10, EC-9) ------------------------------------------------


def test_post_needs_a_valid_csrf_token(app, client, expense_id, monkeypatch):
    # expense_id logged the client in first: that needs CSRF checks off.
    monkeypatch.setitem(app.config, "CSRF_ENABLED", True)
    token = token_in(open_page(client, expense_id), expense_id)
    before = all_rows()

    for expense in (expense_id, 999999):
        for data in ({}, {"csrf_token": "wrong"}, {"csrf_token": ""}):
            response = client.post(url(expense), data=data)

            assert response.status_code == 400
            assert EXPIRED in Page(response.text).text
            assert all_rows() == before

    assert_not_found(client.post(url(999999), data={"csrf_token": token}))
    assert all_rows() == before

    confirm(client, expense_id, data={"csrf_token": token})
    assert all_rows() == without(before, expense_id)


def test_confirming_after_logout_is_rejected(app, client, expense_id, monkeypatch):
    monkeypatch.setitem(app.config, "CSRF_ENABLED", True)
    token = token_in(open_page(client, expense_id), expense_id)
    logout = client.post("/logout", data={"csrf_token": token})
    assert logout.status_code == 302
    before = all_rows()

    response = client.post(url(expense_id), data={"csrf_token": token})

    assert response.status_code == 400
    assert EXPIRED in Page(response.text).text
    assert all_rows() == before


# --- Database function (T-19, section 11) ------------------------------------


def test_remove_expense_deletes_only_the_owners_row(client, user_id):
    other_id = db.create_user("Ravi", "ravi@example.com", "s3cret-pass")
    expense = add(user_id)
    add(user_id, description="Untouched")
    add(other_id)
    before = all_rows()

    assert db.remove_expense(expense, other_id) is False
    assert db.remove_expense(999999, user_id) is False
    assert db.remove_expense(f"{expense} OR 1=1", user_id) is False
    assert all_rows() == before

    assert db.remove_expense(expense, user_id) is True
    assert all_rows() == without(before, expense)

    assert db.remove_expense(expense, user_id) is False
    assert all_rows() == without(before, expense)


# --- Logging, session and failures (T-20, T-21, sections 10, 15, 19) ---------


def test_deleting_logs_the_ids_and_nothing_private(client, user_id, caplog):
    expense = add(user_id, amount=31337.25, description="Private clinic visit")
    caplog.set_level(logging.DEBUG)
    caplog.clear()

    confirm(client, expense)

    message = f"Deleted expense id={expense} user id={user_id}"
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


def test_flash_message_in_the_session_holds_no_private_data(client, user_id):
    expense = add(user_id, amount=31337.25, description="Private clinic visit")

    confirm(client, expense)

    with client.session_transaction() as session:
        assert [text for _, text in session["_flashes"]] == [DELETED]
        stored = str(dict(session))

    assert "31337" not in stored
    assert "31,337" not in stored
    assert "Private clinic visit" not in stored


def test_failed_delete_returns_500_and_keeps_the_row(
    app, client, expense_id, monkeypatch
):
    monkeypatch.setitem(app.config, "PROPAGATE_EXCEPTIONS", False)
    run_sql(
        "CREATE TRIGGER refuse_delete BEFORE DELETE ON expenses "
        "BEGIN SELECT RAISE(ABORT, 'write refused'); END"
    )
    before = all_rows()

    response = client.post(url(expense_id))

    assert response.status_code == 500
    assert "Internal Server Error" in response.text
    assert all_rows() == before
    assert flashes(Page(client.get("/profile").text)) == []


# --- IDs are never reused (T-22, BR-4) ---------------------------------------


def test_deleted_id_is_not_given_to_a_new_expense(client, expense_id):
    confirm(client, expense_id)

    added = client.post("/expenses/add", data=form())
    assert added.status_code == 302
    new_id = all_rows()[-1][0]
    assert new_id != expense_id

    assert_not_found(client.post(url(expense_id)))
    assert row_of(new_id)[0] == new_id


# --- No stubs left (section 26) ----------------------------------------------


def test_no_route_returns_a_coming_in_step_text():
    assert "coming in Step" not in (ROOT / "app.py").read_text()
