"""Every query behind the report tabs.

`build(cur, view, days, traffic)` returns one tab's data for the selected
property. All views share the same period, traffic filter and definitions, so
the same figure is the same number on every tab.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import google_analytics_store as store

VIEWS = ("overview", "ai", "pages", "audience")
TABLE_ROWS = 200
CHANGES = 3              # rises, and as many drops

# Pages to work on: what counts as advice and what is noise.
ADVICE_FROM = 1000       # the busiest pages it looks at
ADVICE_ROWS = 5          # per list
MIN_SESSIONS = 50
MIN_GAIN = 5             # engaged sessions or key events
FALLS_SHORT = 0.9        # times the average, or lower
STANDS_OUT = 1.25        # times the average, or higher
UNKNOWN_PAGES = ("", "(not set)")


@dataclass(frozen=True)
class Dataset:
    table: str
    where: str
    measures: dict[str, str]     # name -> SQL, always something that adds up


_COUNTS = {"sessions": "sessions", "engaged_sessions": "engaged_sessions", "key_events": "key_events"}

_VISITS = {**_COUNTS, "seconds": "average_session_duration * sessions",
           "ai_sessions": "CASE WHEN is_llm_referrer THEN sessions ELSE 0 END"}

DATASETS = {
    "all": Dataset("ga_sessions_daily", "true", _VISITS),
    "ai": Dataset("ga_sessions_daily", "is_llm_referrer", _VISITS),
    "other": Dataset("ga_sessions_daily", "NOT is_llm_referrer", _VISITS),
    # A separate Google report, with scrolling and returning visitors.
    "organic": Dataset("ga_seo_landing_daily", "channel_group = 'Organic Search'", {
        **_COUNTS, "seconds": "user_engagement_duration", "scrolled_users": "scrolled_users", "users": "total_users",
        "returning_sessions": "CASE WHEN new_vs_returning = 'returning' THEN sessions ELSE 0 END"}),
}


@dataclass(frozen=True)
class Period:
    property_id: str
    start: date
    end: date
    compared: bool       # is the period before it fully synced?

    @property
    def params(self) -> dict[str, Any]:
        days = (self.end - self.start).days + 1
        return {"property": self.property_id, "start": self.start, "end": self.end,
                "previous_start": self.start - timedelta(days=days)}


def build(cur, view: str, days: int, traffic: str) -> dict[str, Any]:
    selected = store.selected_property(cur)
    period = _period(cur, selected["property_id"], days) if selected else None
    if not period:
        return {"property": selected, "period": None}
    return {"property": selected,
            "period": {"start": period.start, "end": period.end, "compared": period.compared},
            **_BUILDERS[view](cur, period, traffic)}


def _overview(cur, period: Period, traffic: str) -> dict[str, Any]:
    return {"totals": _totals(cur, period, traffic),
            "daily": _daily(cur, period, "all", "CASE WHEN is_llm_referrer THEN 'ai' ELSE 'other' END", ("ai", "other")),
            "changes": {"pages": _changes(cur, period, traffic, "landing_page"),
                        "sources": _changes(cur, period, traffic, "session_source")} if period.compared else None,
            "sources": _breakdown(cur, period, traffic, "session_source", also="session_medium"),
            "pages": _breakdown(cur, period, traffic, "landing_page")}


def _ai(cur, period: Period, _traffic: str) -> dict[str, Any]:
    return {"totals": _totals(cur, period, "ai"), "others": _totals(cur, period, "other"),
            "daily": _daily(cur, period, "ai", "llm_referrer_label"),
            "sources": _breakdown(cur, period, "ai", "llm_referrer_label"),
            "pages": _breakdown(cur, period, "ai", "landing_page", also="llm_referrer_label")}


def _pages(cur, period: Period, traffic: str) -> dict[str, Any]:
    totals = _totals(cur, period, traffic)
    pages = _breakdown(cur, period, traffic, "landing_page", limit=ADVICE_FROM)
    view = {"totals": totals, "advice": pages_to_work_on(pages, totals), "pages": pages[:TABLE_ROWS]}
    if traffic == "organic":     # all from search, so a trend instead of a split by source
        return {**view, "daily": _daily(cur, period, "organic", "'organic'", ("organic",))}
    return {**view, "pages_by_source": _by_source(cur, period, traffic, "landing_page")}


def _audience(cur, period: Period, traffic: str) -> dict[str, Any]:
    return {"countries": _breakdown(cur, period, traffic, "country"),
            "devices": _breakdown(cur, period, traffic, "device_category"),
            "countries_by_source": _by_source(cur, period, traffic, "country")}


_BUILDERS = {"overview": _overview, "ai": _ai, "pages": _pages, "audience": _audience}


# ── Queries ─────────────────────────────────────────────────────────────────


def _period(cur, property_id: str, days: int) -> Period | None:
    """`days` whole days, ending yesterday or on the last day with data (Google
    can be a day or two behind). None when nothing is synced."""
    cur.execute("""
        SELECT min(date), max(date) FROM ga_sessions_daily WHERE property_id = %s AND date < CURRENT_DATE
    """, (property_id,))
    first, end = cur.fetchone()
    if not end:
        return None
    synced = store.read_state(cur, store.sync_key("traffic", property_id)) or {}
    if synced.get("history_from"):   # earlier than the first visit on a quiet site
        first = min(first, date.fromisoformat(synced["history_from"]))
    start = end - timedelta(days=days - 1)
    return Period(property_id, start, end, compared=first <= start - timedelta(days=days))


def _measures(dataset: Dataset, *only: str) -> str:
    """Each measure for this period, and as previous_* for the one before."""
    return ", ".join(
        f"COALESCE(SUM({sql}) FILTER (WHERE date {test} %(start)s), 0)::float AS {prefix}{name}"
        for prefix, test in (("", ">="), ("previous_", "<")) for name, sql in dataset.measures.items() if not only or name in only)


def _from(dataset: Dataset) -> str:
    return (f"FROM {dataset.table} WHERE property_id = %(property)s "
            f"AND date BETWEEN %(previous_start)s AND %(end)s AND {dataset.where}")


def _totals(cur, period: Period, traffic: str) -> dict[str, Any]:
    dataset = DATASETS[traffic]
    cur.execute(f"SELECT {_measures(dataset)} {_from(dataset)}", period.params)
    row = store.dicts(cur)[0]
    totals, previous = _figures(row), _figures(row, "previous_")
    if traffic in ("ai", "other"):   # still the share of all traffic
        cur.execute(f"SELECT {_measures(DATASETS['all'])} {_from(DATASETS['all'])}", period.params)
        everything = store.dicts(cur)[0]
        totals["ai_share"] = _figures(everything)["ai_share"]
        previous["ai_share"] = _figures(everything, "previous_")["ai_share"]
    return {**totals, "previous": previous if period.compared else None}


def _breakdown(cur, period: Period, traffic: str, by: str, *, also: str | None = None, limit: int = TABLE_ROWS) -> list[dict[str, Any]]:
    """Figures per value of `by` (a column name), biggest first."""
    dataset = DATASETS[traffic]
    second = f", {also} AS source" if also else ""
    cur.execute(f"""
        SELECT * FROM (
            SELECT {by} AS name{second}, {_measures(dataset)} {_from(dataset)}
            GROUP BY {by}{f', {also}' if also else ''}
        ) grouped WHERE sessions > 0 ORDER BY sessions DESC, name LIMIT %(limit)s
    """, {**period.params, "limit": limit})
    return [{"name": row["name"], **({"source": row["source"]} if also else {}), **_figures(row),
             "previous_sessions": int(row["previous_sessions"]) if period.compared else None}
            for row in store.dicts(cur)]


def _by_source(cur, period: Period, traffic: str, by: str) -> list[dict[str, Any]]:
    """`_breakdown` per source, or per assistant when only AI is shown."""
    return _breakdown(cur, period, traffic, by, also="llm_referrer_label" if traffic == "ai" else "session_source")


def _changes(cur, period: Period, traffic: str, by: str) -> list[dict[str, Any]]:
    """What gained and lost the most sessions, from the biggest rise to the
    biggest drop. Includes what has no sessions left."""
    dataset = DATASETS[traffic]
    cur.execute(f"""
        WITH ranked AS (
            SELECT *, row_number() OVER (ORDER BY sessions - previous_sessions DESC, name) AS rise,
                      row_number() OVER (ORDER BY sessions - previous_sessions, name) AS drop
            FROM (SELECT {by} AS name, {_measures(dataset, "sessions")} {_from(dataset)} GROUP BY {by}) grouped
        )
        SELECT name, sessions::int, previous_sessions::int FROM ranked
        WHERE (sessions > previous_sessions AND rise <= %(rows)s) OR (sessions < previous_sessions AND drop <= %(rows)s)
        ORDER BY sessions - previous_sessions DESC, name
    """, {**period.params, "rows": CHANGES})
    return store.dicts(cur)


def _daily(cur, period: Period, traffic: str, split: str, always: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    """Sessions per day and `split`, with a row for days without visits."""
    dataset = DATASETS[traffic]
    cur.execute(f"""
        SELECT date, {split}, SUM(sessions)::int {_from(dataset)} AND date >= %(start)s GROUP BY 1, 2
    """, period.params)
    by_day: dict[date, dict[str, int]] = defaultdict(lambda: dict.fromkeys(always, 0))
    for day, name, sessions in cur.fetchall():
        by_day[day][name] = sessions
    count = (period.end - period.start).days + 1
    return [{"date": day, **by_day[day]} for day in (period.start + timedelta(days=n) for n in range(count))]


# ── Pages to work on ────────────────────────────────────────────────────────


def pages_to_work_on(pages: list[dict[str, Any]], average: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Compares each page with the average of the same traffic. A page is in one
    list at most. `gain` is what it would add if it only reached the average."""
    advice: dict[str, list[dict[str, Any]]] = {"leaving": [], "not_acting": [], "promote": []}
    usual_sessions = sum(p["sessions"] for p in pages) / len(pages) if pages else 0
    for page in pages:
        if page["sessions"] < MIN_SESSIONS or page["name"] in UNKNOWN_PAGES:
            continue

        def gain(rate: str) -> int:
            return round(page["sessions"] * (average[rate] - page[rate]) / 100)

        if page["engagement_rate"] <= FALLS_SHORT * average["engagement_rate"]:
            advice["leaving"].append({**page, "gain": gain("engagement_rate")})
        elif page["conversion_rate"] <= FALLS_SHORT * average["conversion_rate"]:
            advice["not_acting"].append({**page, "gain": gain("conversion_rate")})
        elif (page["engagement_rate"] >= average["engagement_rate"]
              and page["conversion_rate"] >= STANDS_OUT * average["conversion_rate"]
              and page["key_events"] >= MIN_GAIN and page["sessions"] < usual_sessions):
            advice["promote"].append(page)
    for name in ("leaving", "not_acting"):
        advice[name] = sorted((p for p in advice[name] if p["gain"] >= MIN_GAIN), key=lambda p: -p["gain"])
    advice["promote"].sort(key=lambda p: -p["conversion_rate"])
    return {name: found[:ADVICE_ROWS] for name, found in advice.items()}


# ── Figures ─────────────────────────────────────────────────────────────────


def _share(part: float, whole: float, digits: int = 1) -> float:
    return round(100 * part / whole, digits) if whole else 0.0


def _figures(row: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    """What the tabs show, worked out from the measures. Bounce rate is Google's
    definition: the share of sessions that were not engaged."""
    m = {name.removeprefix(prefix): value for name, value in row.items() if name.startswith(prefix)}
    sessions = m["sessions"]
    engagement = min(_share(m["engaged_sessions"], sessions), 100.0)
    figures = {
        "sessions": int(sessions),
        "engaged_sessions": int(m["engaged_sessions"]),
        "key_events": int(m["key_events"]),
        "engagement_rate": engagement,
        "bounce_rate": round(100 - engagement, 1) if sessions else 0.0,
        "conversion_rate": _share(m["key_events"], sessions, 2),
        "avg_duration": round(m["seconds"] / sessions, 1) if sessions else 0.0,
    }
    if "ai_sessions" in m:
        figures["ai_share"] = _share(m["ai_sessions"], sessions)
    if "scrolled_users" in m:
        figures["scroll_rate"] = _share(m["scrolled_users"], m["users"])
        figures["returning_share"] = _share(m["returning_sessions"], sessions)
    return figures
