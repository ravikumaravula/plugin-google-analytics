"""Sync: what to fetch from Google Analytics, for which days.

Two reports, because Google allows at most 9 dimensions per report:
  traffic  visits by page, country, device and source → every tab
  organic  visits by page and channel, with scrolling and returning visitors
           → the Organic search filter on Landing Pages

A property's first sync loads its history; later ones re-read the last week,
which Google can still revise. Work goes in steps of a month. Each step saves
its rows and its checkpoint together, so a stopped sync continues from there.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

from nousviz_sdk import get_pg_conn, log_event
from nousviz_sdk.jobs import check_cancelled, heartbeat
from nousviz_sdk.sync import BaseSyncScript

import google_analytics_auth as auth
import google_analytics_store as store
from google_analytics_ai_sources import ai_source
from google_analytics_client import GoogleAnalyticsError, fetch_report

HISTORY_DAYS = 190      # 90 days, the 90 before to compare with, and some slack
OVERLAP_DAYS = 7
STEP_DAYS = 30
MAX_TEXT = 500          # Postgres can't index much longer values


@dataclass(frozen=True)
class Report:
    name: str
    table: str
    dimensions: dict[str, str]     # GA4 name -> column; these identify a row
    counts: dict[str, str]
    averages: dict[str, str]       # per session
    derive: Callable[[dict[str, Any]], dict[str, Any]] = lambda _row: {}


def _ai_columns(row: dict[str, Any]) -> dict[str, Any]:
    name = ai_source(row["session_source"])
    return {"is_llm_referrer": bool(name), "llm_referrer_label": name}


TRAFFIC = Report(
    name="traffic",
    table="ga_sessions_daily",
    # Not pageReferrer: it is the previous page of every page view, so one
    # session would come back in several rows and be counted more than once.
    dimensions={
        "date": "date", "landingPage": "landing_page", "country": "country", "deviceCategory": "device_category",
        "sessionSource": "session_source", "sessionMedium": "session_medium",
    },
    counts={
        "sessions": "sessions", "engagedSessions": "engaged_sessions", "keyEvents": "key_events",
        "totalUsers": "total_users", "activeUsers": "active_users",
    },
    averages={"averageSessionDuration": "average_session_duration", "bounceRate": "bounce_rate"},
    derive=_ai_columns,
)

ORGANIC = Report(
    name="organic",
    table="ga_seo_landing_daily",
    dimensions={
        "date": "date", "landingPage": "landing_page", "sessionDefaultChannelGroup": "channel_group",
        "deviceCategory": "device_category", "newVsReturning": "new_vs_returning",
    },
    counts={
        "sessions": "sessions", "engagedSessions": "engaged_sessions", "keyEvents": "key_events",
        "userEngagementDuration": "user_engagement_duration", "screenPageViews": "screen_page_views",
        "scrolledUsers": "scrolled_users", "totalUsers": "total_users", "newUsers": "new_users",
    },
    averages={"bounceRate": "bounce_rate"},
)


class GoogleAnalyticsSync(BaseSyncScript):
    plugin_id = auth.PLUGIN_SLUG

    def run(self, since: datetime | None = None) -> dict[str, Any]:
        """`since` is core's last successful run, of any property. It is not
        used: each property and report has its own checkpoint."""
        token = auth.fetch_access_token()
        with get_pg_conn() as conn:
            selected = store.selected_property(conn.cursor())
        if not selected:
            raise RuntimeError("No GA4 property selected. Choose one on the Setup tab.")
        property_id = selected["property_id"]

        result: dict[str, Any] = {"property_id": property_id, "organic_failed": False}
        result["rows_written"], finished = _sync_report(TRAFFIC, token, property_id)
        if finished:
            try:
                result["organic_rows_written"], finished = _sync_report(ORGANIC, token, property_id)
                _set_organic_error(None)
            except GoogleAnalyticsError as exc:
                # Some properties don't support this mix of fields. The other
                # tabs don't need it, so the sync still counts as a success.
                log_event("warning", "The organic search report failed", detail={"error": str(exc), "status": exc.status_code})
                _set_organic_error(exc)
                result["organic_failed"] = True
        if not finished:
            result["cancelled"] = True
        log_event("info", f"GA sync {'stopped' if not finished else 'complete'} for property {property_id}", detail=result)
        return result


def _sync_report(report: Report, token: str, property_id: str) -> tuple[int, bool]:
    """Bring one report up to date. Returns rows saved, and False if stopped."""
    key = store.sync_key(report.name, property_id)
    with get_pg_conn() as conn:
        state = store.read_state(conn.cursor(), key)
    today = datetime.now(timezone.utc).date()
    if state:
        start = date.fromisoformat(state["synced_to"]) - timedelta(days=OVERLAP_DAYS)
    else:
        start = today - timedelta(days=HISTORY_DAYS)
        state = {"history_from": start.isoformat()}

    written = 0
    while start <= today:
        if check_cancelled():
            return written, False
        end = min(start + timedelta(days=STEP_DAYS - 1), today)
        rows = _table_rows(report, property_id, fetch_report(
            token, property_id=property_id, dimensions=list(report.dimensions),
            metrics=[*report.counts, *report.averages], start=start.isoformat(), end=end.isoformat()))
        if not rows:
            log_event("info", f"Google has no {report.name} rows from {start} to {end}")
        with get_pg_conn() as conn:
            cur = conn.cursor()
            written += store.replace_days(cur, report.table, rows, property_id, start, end)
            store.save_state(cur, key, {**state, "synced_to": end.isoformat(),
                                        "completed_at": datetime.now(timezone.utc).isoformat()})
        heartbeat(progress={"report": report.name, "synced_to": end.isoformat(), "rows_written": written})
        start = end + timedelta(days=1)
    return written, True


def _table_rows(report: Report, property_id: str, google_rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Google's rows as table rows. Values that are the same once shortened are
    added up; averages are weighted by sessions."""
    merged: dict[tuple, dict[str, Any]] = {}
    for source in google_rows:
        dimensions = {column: source[name][:MAX_TEXT] for name, column in report.dimensions.items()}
        try:
            dimensions["date"] = datetime.strptime(dimensions["date"], "%Y%m%d").date()
        except ValueError:
            continue      # Google's "(other)" row, which belongs to no day
        counts = {column: round(_number(source[name])) for name, column in report.counts.items()}
        averages = {column: _number(source[name]) for name, column in report.averages.items()}
        row = merged.setdefault(tuple(dimensions.values()), {
            "property_id": property_id, **dimensions, **dict.fromkeys(counts, 0), **dict.fromkeys(averages, 0.0)})
        sessions = row["sessions"] + counts["sessions"]
        for column, value in averages.items():
            if sessions:
                row[column] = (row[column] * row["sessions"] + value * counts["sessions"]) / sessions
        for column, value in counts.items():
            row[column] += value
    return [{**row, **report.derive(row)} for row in merged.values()]


def _number(value: str) -> float:
    try:
        return float(value)
    except ValueError:
        return 0.0


def _set_organic_error(error: Exception | None) -> None:
    with get_pg_conn() as conn:
        cur = conn.cursor()
        if error:
            store.save_state(cur, store.ORGANIC_ERROR, {"error": str(error), "at": datetime.now(timezone.utc).isoformat()})
        else:
            store.delete_state(cur, store.ORGANIC_ERROR)


if __name__ == "__main__":
    GoogleAnalyticsSync().main()
