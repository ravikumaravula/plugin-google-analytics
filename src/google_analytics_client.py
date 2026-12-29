"""Calls to Google: OAuth, the property list (Admin API) and reports (Data API).

Nothing here knows about NousViz or the database.
"""

from __future__ import annotations

import time
from typing import Any
from urllib.parse import urlencode

import requests

OAUTH_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"
ACCOUNTS_URL = "https://analyticsadmin.googleapis.com/v1beta/accountSummaries"
REPORT_URL = "https://analyticsdata.googleapis.com/v1beta/properties/{property_id}:runReport"

SCOPE = "https://www.googleapis.com/auth/analytics.readonly"

TIMEOUT = 60
MAX_WAIT = 60            # seconds between tries, whatever Retry-After says
PAGE_SIZE = 100_000      # Google allows up to 250,000 rows per request
TEMPORARY = {429, 500, 502, 503, 504}


class GoogleAnalyticsError(RuntimeError):
    """Google refused a request or couldn't be reached. The message can hold
    Google's own error text: log it, don't show it in the browser."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def _wait_seconds(retry_after: str | None, attempt: int) -> int:
    if retry_after and retry_after.isdigit():
        return min(int(retry_after), MAX_WAIT)
    return 2 ** (attempt + 1)     # also for the date form of Retry-After


def _call(method: str, url: str, *, tries: int, **kwargs: Any) -> dict[str, Any]:
    """One request, repeated while the failure is temporary. Page requests use
    few tries, because someone is waiting; the sync uses more."""
    failure = GoogleAnalyticsError("no attempt made")
    for attempt in range(tries):
        retry_after = None
        try:
            response = requests.request(method, url, timeout=TIMEOUT, **kwargs)
        except (requests.ConnectionError, requests.Timeout) as exc:
            failure = GoogleAnalyticsError(f"{url}: {exc.__class__.__name__}")
        else:
            if response.status_code < 400:
                return response.json()
            failure = GoogleAnalyticsError(f"{url}: HTTP {response.status_code}: {response.text[:300]}", response.status_code)
            if response.status_code not in TEMPORARY:
                break
            retry_after = response.headers.get("Retry-After")
        if attempt < tries - 1:
            time.sleep(_wait_seconds(retry_after, attempt))
    raise failure


# ── OAuth ───────────────────────────────────────────────────────────────────


def build_auth_url(client_id: str, redirect_uri: str, state: str) -> str:
    """Google's consent screen."""
    return f"{OAUTH_AUTH_URL}?" + urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": SCOPE,
        "state": state,
        "access_type": "offline",   # both are needed to get a refresh token,
        "prompt": "consent",        # also when the user connected before
    })


def exchange_code_for_tokens(*, code: str, client_id: str, client_secret: str, redirect_uri: str) -> dict[str, Any]:
    """Swap the one-time code for tokens. A code works once, so no retry."""
    return _call("POST", OAUTH_TOKEN_URL, tries=1, data={
        "grant_type": "authorization_code", "code": code, "client_id": client_id,
        "client_secret": client_secret, "redirect_uri": redirect_uri,
    })


def refresh_access_token(*, refresh_token: str, client_id: str, client_secret: str) -> dict[str, Any]:
    """A new access token, valid for an hour."""
    return _call("POST", OAUTH_TOKEN_URL, tries=2, data={
        "grant_type": "refresh_token", "refresh_token": refresh_token,
        "client_id": client_id, "client_secret": client_secret,
    })


# ── Analytics ───────────────────────────────────────────────────────────────


def _bearer(access_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}", "User-Agent": "nousviz-plugin-google-analytics"}


def list_account_summaries(access_token: str) -> list[dict[str, Any]]:
    """Every account the user can see, with its GA4 properties."""
    accounts: list[dict[str, Any]] = []
    params: dict[str, Any] = {"pageSize": 200}
    while True:
        page = _call("GET", ACCOUNTS_URL, tries=2, headers=_bearer(access_token), params=dict(params))
        accounts += page.get("accountSummaries") or []
        if not page.get("nextPageToken"):
            return accounts
        params["pageToken"] = page["nextPageToken"]


def fetch_report(access_token: str, *, property_id: str, dimensions: list[str], metrics: list[str],
                 start: str, end: str) -> list[dict[str, str]]:
    """All rows of a report, as {dimension or metric name: value}."""
    rows: list[dict[str, str]] = []
    while True:
        page = _call("POST", REPORT_URL.format(property_id=property_id), tries=4, headers=_bearer(access_token), json={
            "dimensions": [{"name": d} for d in dimensions],
            "metrics": [{"name": m} for m in metrics],
            "dateRanges": [{"startDate": start, "endDate": end}],
            # A fixed order, so that no row is skipped or repeated between pages.
            "orderBys": [{"dimension": {"dimensionName": d}} for d in dimensions],
            "limit": str(PAGE_SIZE),
            "offset": str(len(rows)),
        }).get("rows") or []
        for row in page:
            values = [cell.get("value", "") for cell in row["dimensionValues"] + row["metricValues"]]
            rows.append(dict(zip(dimensions + metrics, values)))
        if len(page) < PAGE_SIZE:
            return rows
