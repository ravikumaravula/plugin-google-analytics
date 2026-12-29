"""Saved credentials → a Google access token, for the API routes and the sync."""

from __future__ import annotations

import nousviz_sdk
import nousviz_sdk.settings

import google_analytics_client

PLUGIN_SLUG = "google-analytics"


class NotConnected(RuntimeError):
    """A setup step is missing. The message says which, and is safe to show."""


def redirect_setting_key(user_id: str) -> str:
    """Setting that holds the redirect URL of a user's sign-in in progress.
    Google wants the same URL again when the code is exchanged."""
    return f"oauth_redirect_url.{user_id}"


def client_credentials() -> tuple[str, str]:
    """The OAuth Client ID and Secret from the Settings tab."""
    client_id = nousviz_sdk.settings.get_connection_field(PLUGIN_SLUG, "client_id")
    client_secret = nousviz_sdk.get_credential(PLUGIN_SLUG, "client_secret")
    if not client_id or not client_secret:
        raise NotConnected("Save the OAuth Client ID and Secret first. The Setup tab shows each step.")
    return client_id, client_secret


def fetch_access_token() -> str:
    """A fresh token on every call: it lasts an hour and syncs are 12 hours apart."""
    client_id, client_secret = client_credentials()
    refresh_token = nousviz_sdk.get_credential(PLUGIN_SLUG, "google_refresh_token")
    if not refresh_token:
        raise NotConnected("Not connected to Google. Click Connect with Google on the Setup tab.")
    return google_analytics_client.refresh_access_token(
        refresh_token=refresh_token, client_id=client_id, client_secret=client_secret)["access_token"]
