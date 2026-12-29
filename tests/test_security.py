"""Error messages, OAuth scope and version."""

from __future__ import annotations

import logging
from urllib.parse import parse_qs, urlparse

import pytest
import yaml
from conftest import ROOT

INTERNAL = "relation secret_table: password=hunter2"


@pytest.mark.parametrize("method, path", [("GET", "/health-check"), ("GET", "/setup"), ("GET", "/report/ai"),
                                         ("POST", "/properties/123/select")])
def test_database_errors_are_logged_not_returned(nousviz, caplog, method, path):
    nousviz.caller.role, nousviz.db.error = "admin", RuntimeError(INTERNAL)
    with caplog.at_level(logging.ERROR, logger="nousviz.plugin.google-analytics"):
        response = nousviz.call(method, path)
    assert response.status_code == 500 and INTERNAL not in response.text
    assert INTERNAL in caplog.text


def test_google_errors_are_logged_not_returned(nousviz, caplog, monkeypatch):
    def refuse(**_k):
        raise nousviz.google.GoogleAnalyticsError(INTERNAL, status_code=400)
    monkeypatch.setattr(nousviz.google, "refresh_access_token", refuse)
    nousviz.caller.role = "admin"
    with caplog.at_level(logging.ERROR, logger="nousviz.plugin.google-analytics"):
        response = nousviz.call("POST", "/properties/refresh")
    assert response.status_code == 502 and INTERNAL not in response.text and "HTTP 400" in response.text
    assert INTERNAL in caplog.text


def test_google_is_asked_for_read_only_analytics_and_nothing_more(nousviz):
    query = parse_qs(urlparse(nousviz.google.build_auth_url("id", "https://x.test/cb", "state")).query)
    assert query["scope"] == ["https://www.googleapis.com/auth/analytics.readonly"]
    assert "include_granted_scopes" not in query


def test_health_check_reports_the_manifest_version(nousviz):
    nousviz.caller.role = "viewer"
    version = yaml.safe_load((ROOT / "plugin.yaml").read_text())["version"]
    assert nousviz.call("GET", "/health-check").json()["version"] == version
    assert f"## [{version}]" in (ROOT / "CHANGELOG.md").read_text()


def test_password_fields_are_hidden_on_the_settings_form():
    """Core encrypts `type: password`, but its form only hides `secret: true`."""
    manifest = yaml.safe_load((ROOT / "plugin.yaml").read_text())
    fields = [field for connection in manifest["connections"] for field in connection["fields"]]
    passwords = [field for field in fields if field["type"] == "password"]
    assert passwords and all(field.get("secret") is True for field in passwords)
