"""The redirect URL: worked out from the browser's address, the same in both
Google requests, and replaceable from Settings."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import pytest

USER = "00000000-0000-0000-0000-000000000000"   # conftest's signed-in user
CALLBACK = "/api/oauth/callback/google-analytics"


@pytest.fixture
def connect(nousviz, monkeypatch):
    """connect(origin) clicks Connect, then lets Google call back. Returns the
    redirect URL sent to Google each time."""
    nousviz.caller.role = "admin"
    exchanged = []

    def exchange(**kwargs):
        exchanged.append(kwargs["redirect_uri"])
        return {"refresh_token": "r", "access_token": "a"}
    monkeypatch.setattr(nousviz.google, "exchange_code_for_tokens", exchange)

    def run(origin):
        response = nousviz.call("POST", "/auth/start", origin=origin)
        assert response.status_code == 200, response.text
        nousviz.oauth.handle_callback(code="c", user_id=USER)
        return parse_qs(urlparse(response.json()["url"]).query)["redirect_uri"][0], exchanged[-1]
    return run


@pytest.mark.parametrize("origin", ["https://data.client.com", "http://localhost:5173"])
def test_built_from_the_address_the_browser_uses(connect, origin):
    assert connect(origin) == (origin + CALLBACK, origin + CALLBACK)


def test_custom_url_wins(nousviz, connect):
    nousviz.fields["custom_redirect_url"] = " https://public.example.com/cb "
    assert connect("http://10.0.0.5") == ("https://public.example.com/cb",) * 2
    assert nousviz.call("GET", "/setup").json()["custom_redirect_url"] == "https://public.example.com/cb"


def test_a_saved_url_from_older_versions_is_ignored(nousviz, connect):
    nousviz.fields["redirect_uri"] = "https://nousviz.online" + CALLBACK
    assert connect("https://data.client.com")[0] == "https://data.client.com" + CALLBACK
    assert nousviz.call("GET", "/setup").json()["custom_redirect_url"] == ""


@pytest.mark.parametrize("headers", [{}, {"origin": "null"}, {"origin": "javascript://x"}])
def test_unknown_address_asks_for_a_custom_url(nousviz, headers):
    nousviz.caller.role = "admin"
    response = nousviz.call("POST", "/auth/start", **headers)
    assert response.status_code == 400 and "Custom redirect URL" in response.json()["detail"]


def test_callback_without_a_started_sign_in_fails(nousviz):
    with pytest.raises(RuntimeError, match="Redirect URL missing"):
        nousviz.oauth.handle_callback(code="c", user_id="someone-else")
