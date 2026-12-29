"""What the Setup and report routes answer in each state."""

import pytest


@pytest.fixture
def admin(nousviz):
    nousviz.caller.role = "admin"
    return nousviz


def test_setup_shows_what_is_done(admin):
    body = admin.call("GET", "/setup").json()
    assert body["has_credentials"] and body["connected"] and body["selected_property_id"] == "123"
    assert body["last_sync"] is None and body["organic_failed"] is False


def test_setup_before_anything_is_done(admin):
    admin.fields.clear(), admin.credentials.clear()
    body = admin.call("GET", "/setup").json()
    assert not body["has_credentials"] and not body["connected"]


def test_actions_say_which_step_is_missing(admin):
    del admin.credentials["google_refresh_token"]
    refresh = admin.call("POST", "/properties/refresh")
    assert refresh.status_code == 400 and "Connect with Google" in refresh.json()["detail"]
    admin.fields.clear()
    connect = admin.call("POST", "/auth/start", origin="https://nousviz.test")
    assert connect.status_code == 400 and "Client ID" in connect.json()["detail"]


def test_an_unknown_property_is_refused(admin):
    assert admin.call("POST", "/properties/999/select").status_code == 404


@pytest.mark.parametrize("query, status", [
    ("overview", 200), ("ai?days=90", 200), ("pages?traffic=organic", 200), ("audience?days=7&traffic=other", 200),
    ("nope", 422), ("overview?days=5000", 422), ("overview?traffic=x", 422), ("overview?traffic=organic", 422),
])
def test_report_accepts_only_known_options(admin, query, status):
    assert admin.call("GET", f"/report/{query}").status_code == status


def test_nothing_synced_yet_is_not_an_error(admin):
    assert admin.call("GET", "/report/overview").json()["period"] is None


def test_a_failed_property_list_does_not_stop_the_sign_in(admin, monkeypatch):
    def refuse(_token):
        raise admin.google.GoogleAnalyticsError("no", 403)
    monkeypatch.setattr(admin.google, "list_account_summaries", refuse)
    monkeypatch.setattr(admin.google, "exchange_code_for_tokens", lambda **k: {"refresh_token": "r", "access_token": "a"})
    admin.call("POST", "/auth/start", origin="https://nousviz.test")
    result = admin.oauth.handle_callback("code", "00000000-0000-0000-0000-000000000000")
    assert result.credentials["google_refresh_token"] == "r" and "google_access_token" not in result.credentials
