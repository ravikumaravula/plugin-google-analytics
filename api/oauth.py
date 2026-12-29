"""Google's callback, declared as `oauth.callback_handler` in plugin.yaml.

Core receives Google's redirect at /api/oauth/callback/google-analytics,
checks the state token and calls `handle_callback`. It then encrypts and
stores the credentials returned here, and sends the browser to the Setup tab.
If this raises, the browser gets `?oauth_error=handler_failed` and only the
server log has the reason.
"""

from __future__ import annotations

import sys
from pathlib import Path

from nousviz_sdk import get_pg_conn, log_event
from nousviz_sdk.oauth import OAuthCallbackResult
from nousviz_sdk.settings import get_setting

_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import google_analytics_auth as auth  # noqa: E402
import google_analytics_client as google  # noqa: E402
import google_analytics_store as store  # noqa: E402


def handle_callback(code: str, user_id: str) -> OAuthCallbackResult:
    client_id, client_secret = auth.client_credentials()
    redirect_uri = get_setting(auth.PLUGIN_SLUG, auth.redirect_setting_key(user_id))
    if not redirect_uri:
        raise RuntimeError("Redirect URL missing: this sign-in was not started with Connect with Google.")

    tokens = google.exchange_code_for_tokens(
        code=code, client_id=client_id, client_secret=client_secret, redirect_uri=redirect_uri)
    if not tokens.get("refresh_token"):
        raise RuntimeError("Google did not return a refresh token. Connect with Google again.")

    # So that the property list is there when the browser returns. The user can
    # also load it with Refresh from Google, so a failure doesn't stop the sign-in.
    try:
        summaries = google.list_account_summaries(tokens["access_token"])
        with get_pg_conn() as conn:
            store.save_properties(conn.cursor(), summaries)
    except google.GoogleAnalyticsError as exc:
        log_event("warning", "Connected to Google, but the property list failed", detail={"error": str(exc)})

    return OAuthCallbackResult(
        credentials={"google_refresh_token": tokens["refresh_token"], "google_scope": tokens.get("scope", "")},
        credential_type="oauth2",
    )
