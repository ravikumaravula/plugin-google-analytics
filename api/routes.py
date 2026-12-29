"""HTTP routes: read the request, call `src/`, return the answer.

  GET  /health-check             version and row counts
  GET  /setup                    everything the Setup tab shows
  GET  /report/{view}            everything a report tab shows
  POST /auth/start               Connect with Google: returns the consent URL
  POST /properties/refresh       read the property list from Google again
  POST /properties/{id}/select   choose the property to sync and show

Core enforces roles from the `permissions:` block in plugin.yaml: GETs need
`read` (viewer and up), POSTs need `configure` (admin and up) and a recent
password check. The SDK gives plugins no way to look up a role themselves.

Google sends the user back to core's callback, which calls api/oauth.py.
Starting a sync is core's own POST /api/plugins/google-analytics/sync.
"""

from __future__ import annotations

import logging
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Literal
from urllib.parse import urlsplit

import yaml
from fastapi import APIRouter, Depends, HTTPException, Request

from nousviz_sdk import get_credential, get_pg_conn, log_event, start_oauth_flow
from nousviz_sdk.settings import get_connection_field, set_setting

_PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(_PLUGIN_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_PLUGIN_ROOT / "src"))

import google_analytics_auth as auth  # noqa: E402
import google_analytics_client as google  # noqa: E402
import google_analytics_reports as reports  # noqa: E402
import google_analytics_store as store  # noqa: E402

PLUGIN_SLUG = auth.PLUGIN_SLUG
BASE = f"/plugins/{PLUGIN_SLUG}"
VERSION = str(yaml.safe_load((_PLUGIN_ROOT / "plugin.yaml").read_text(encoding="utf-8"))["version"])

router = APIRouter()

# Core writes this logger to /system/logs. log_event() can't be used for errors
# here: in the API process it only prints the message and drops the detail.
logger = logging.getLogger(f"nousviz.plugin.{PLUGIN_SLUG}")


def _require_analyst(request: Request) -> str:
    """Second line of defence: refuses callers who aren't signed in.

    Despite its name (the one the authoring guide uses) it does NOT check the
    role. That is the `permissions:` block's job; see the module docstring."""
    identity = getattr(request.state, "user_identity", None)
    if not identity:
        raise HTTPException(status_code=401, detail="Auth required")
    return identity


def _log_failure(message: str) -> None:
    """Log the current exception for operators. The browser only ever gets a
    plain message: database and Google errors can contain internals."""
    logger.exception(message, extra={"source_override": "plugin_route", "plugin_id": PLUGIN_SLUG})


@contextmanager
def _database(failure: str) -> Iterator[Any]:
    """A cursor in one transaction. An error is logged, and the browser gets `failure`."""
    try:
        with get_pg_conn() as conn:
            yield conn.cursor()
    except HTTPException:
        raise
    except Exception:
        _log_failure(failure)
        raise HTTPException(status_code=500, detail=f"{failure}. See /system/logs for details.")


# ── Reading ─────────────────────────────────────────────────────────────────


@router.get(f"{BASE}/health-check")
def health_check(_: str = Depends(_require_analyst)) -> dict[str, Any]:
    """Installed version and row counts."""
    with _database("Health check failed") as cur:
        counts = {}
        for name, table in (("properties", "ga_properties"), ("sessions_rows", "ga_sessions_daily"),
                            ("organic_rows", "ga_seo_landing_daily")):
            cur.execute(f"SELECT count(*) FROM {table}")
            (counts[f"{name}_count"],) = cur.fetchone()
        selected = store.selected_property(cur)
    return {"plugin": PLUGIN_SLUG, "version": VERSION, "ok": True, **counts,
            "selected_property_id": selected and selected["property_id"]}


@router.get(f"{BASE}/setup")
def setup(_: str = Depends(_require_analyst)) -> dict[str, Any]:
    """Which setup steps are done, and what each step needs."""
    with _database("Could not load the setup") as cur:
        properties = store.list_properties(cur)
        selected = next((p["property_id"] for p in properties if p["is_selected"]), None)
        last_sync = store.read_state(cur, store.sync_key("traffic", selected)) if selected else None
        organic_error = store.read_state(cur, store.ORGANIC_ERROR)
    try:
        has_credentials = bool(auth.client_credentials())
    except auth.NotConnected:
        has_credentials = False
    return {
        "custom_redirect_url": _custom_redirect_url(),
        "has_credentials": has_credentials,
        "connected": bool(get_credential(PLUGIN_SLUG, "google_refresh_token")),
        "properties": properties,
        "selected_property_id": selected,
        "last_sync": last_sync and {k: last_sync.get(k) for k in ("history_from", "synced_to", "completed_at")},
        "organic_failed": bool(organic_error),
    }


@router.get(f"{BASE}/report/{{view}}")
def report(
    view: Literal[reports.VIEWS],
    days: Literal["7", "28", "90"] = "28",
    traffic: Literal["all", "ai", "other", "organic"] = "all",
    _: str = Depends(_require_analyst),
) -> dict[str, Any]:
    """One report tab for the selected property. `organic` only exists for pages."""
    if traffic == "organic" and view != "pages":
        raise HTTPException(status_code=422, detail="Organic search is only available for landing pages.")
    with _database("Could not load the report") as cur:
        return reports.build(cur, view, int(days), traffic)


# ── Connecting and choosing a property ──────────────────────────────────────


def _custom_redirect_url() -> str:
    return (get_connection_field(PLUGIN_SLUG, "custom_redirect_url") or "").strip()


def _redirect_url(request: Request) -> str:
    """Where Google sends the user back: core's callback on the address the
    browser is using, unless Settings has a custom URL. The Setup tab shows
    the same URL. Google only accepts URLs registered in the operator's own
    Google Cloud project, whatever Origin says."""
    custom = _custom_redirect_url()
    if custom:
        return custom
    origin = urlsplit(request.headers.get("origin", ""))
    if origin.scheme not in ("http", "https") or not origin.netloc:
        raise HTTPException(status_code=400, detail=(
            "Could not work out this server's address. Enter a Custom redirect URL on the Settings tab."))
    return f"{origin.scheme}://{origin.netloc}/api/oauth/callback/{PLUGIN_SLUG}"


@router.post(f"{BASE}/auth/start")
def auth_start(request: Request, identity: str = Depends(_require_analyst)) -> dict[str, Any]:
    """Start connecting to Google. The browser opens the returned URL."""
    try:
        client_id, _secret = auth.client_credentials()
    except auth.NotConnected as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    redirect_url = _redirect_url(request)

    # Core matches the sign-in to a user id. The identity string would be
    # stored too, but then fail later as invalid_state, without a log entry.
    user_id = getattr(request.state, "real_user_id", None)
    if not user_id:
        raise HTTPException(status_code=401, detail="Sign in to NousViz to connect Google.")

    set_setting(PLUGIN_SLUG, auth.redirect_setting_key(user_id), redirect_url)
    state = start_oauth_flow(plugin_slug=PLUGIN_SLUG, user_id=user_id, return_to=f"/plugin/{PLUGIN_SLUG}/setup")
    log_event("info", "Connecting to Google started", detail={"user": identity})
    return {"url": google.build_auth_url(client_id=client_id, redirect_uri=redirect_url, state=state)}


@router.post(f"{BASE}/properties/refresh")
def refresh_properties(_: str = Depends(_require_analyst)) -> dict[str, Any]:
    """Read the property list from Google again."""
    try:
        summaries = google.list_account_summaries(auth.fetch_access_token())
    except auth.NotConnected as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except google.GoogleAnalyticsError as exc:
        _log_failure("Reading the property list failed")
        answer = f"Google refused the request (HTTP {exc.status_code})" if exc.status_code else "Google could not be reached"
        raise HTTPException(status_code=502, detail=f"{answer}. Try Connect with Google again, or see /system/logs for details.")
    with _database("Could not save the property list") as cur:
        return {"count": store.save_properties(cur, summaries)}


@router.post(f"{BASE}/properties/{{property_id}}/select")
def select_property(property_id: str, _: str = Depends(_require_analyst)) -> dict[str, Any]:
    """Choose the property to sync and show. Data of other properties stays."""
    with _database("Could not select the property") as cur:
        selected = store.select_property(cur, property_id)
    if not selected:
        raise HTTPException(status_code=404, detail="That property is not in the list. Refresh it from Google.")
    return selected
