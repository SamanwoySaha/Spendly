import re

import pytest

from tests.test_profile import login


def analytics_link(html):
    """Return the opening tag of the Analytics nav link, or None."""
    nav = re.search(r'<nav class="navbar">.*?</nav>', html, re.S)[0]
    match = re.search(r"(<a [^>]*>)\s*Analytics\s*</a>", nav, re.S)
    return match and match[1]


def test_analytics_requires_login(client):
    response = client.get("/analytics")
    assert response.status_code == 302
    assert response.headers["Location"] == "/login"

    login(client)
    response = client.get("/analytics")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert "Advanced Analytics</h1>" in response.text

    client.post("/logout")
    assert client.get("/analytics").status_code == 302


@pytest.mark.parametrize("path", ["/", "/login", "/register", "/terms"])
def test_visitors_do_not_see_the_link(client, path):
    assert analytics_link(client.get(path).text) is None


@pytest.mark.parametrize("path", ["/", "/profile", "/analytics"])
def test_link_is_active_only_on_its_own_page(client, path):
    login(client)
    link = analytics_link(client.get(path).text)

    assert 'href="/analytics"' in link
    assert ('aria-current="page"' in link) == (path == "/analytics")


def test_only_one_nav_link_is_active(client):
    login(client)
    assert client.get("/analytics").text.count('aria-current="page"') == 1


def test_page_files_exist(client):
    login(client)
    html = client.get("/analytics").text
    files = set(re.findall(r'(?:src|href)="(/static/[^"]+)"', html))

    assert "/static/css/analytics.css" in files
    assert len([path for path in files if path.endswith(".svg")]) == 5
    for path in files:
        assert client.get(path).status_code == 200, path
