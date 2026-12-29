"""Fill a local NousViz with a made-up website, or remove it again.

Runs the plugin's real sync with a stand-in for Google, so every tab can be
seen without a Google account. Nothing leaves this computer. Install the plugin
first, then from the nousviz-app folder:

    .venv/bin/python plugins/installed/google-analytics/demo/load.py
    .venv/bin/python plugins/installed/google-analytics/demo/load.py --remove

The demo is a property of its own, "Demo site", so data of real properties
stays as it is. Loading selects the demo; choose yours again on the Setup tab.
"""

from __future__ import annotations

import contextlib
import random
import sys
from collections import defaultdict
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterator
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent.parent / "src"), str(Path.cwd() / "sdk")]

import google_analytics_store as store  # noqa: E402
import google_analytics_sync as sync  # noqa: E402

PROPERTY_ID = "demo"
VISITS_PER_DAY = 600
RECENT = 28          # days in which some pages and sources change

# page: (weight, share engaged, key events per engaged visit, growth in the last 28 days)
PAGES = {
    "/": (20, .52, .040, 1), "/best-online-casinos": (16, .72, .050, 1), "/bonuses/no-deposit": (13, .38, .040, 1),
    "/reviews/lucky-star": (11, .74, .045, 1), "/guides/blackjack-strategy": (9, .76, .040, 1.9),
    "/guides/how-rtp-works": (7, .80, .035, 1), "/payments/paypal-casinos": (8, .72, .006, 1),
    "/news/new-regulation": (6, .30, .010, 1), "/reviews/royal-spin": (7, .60, .035, .45),
    "/tools/bonus-calculator": (3, .88, .100, 1),
}
# (source, medium): (weight, channel, growth in the last 28 days)
SOURCES = {
    ("google", "organic"): (44, "Organic Search", 1), ("(direct)", "(none)"): (21, "Direct", 1),
    ("bing", "organic"): (7, "Organic Search", 1), ("newsletter", "email"): (6, "Email", 1),
    ("facebook.com", "referral"): (6, "Organic Social", .5), ("google", "cpc"): (5, "Paid Search", 1.3),
    ("chatgpt.com", "referral"): (5, "Referral", 1), ("perplexity.ai", "referral"): (2.4, "Referral", 1),
    ("gemini.google.com", "referral"): (1.5, "Referral", 1), ("copilot.microsoft.com", "referral"): (.9, "Referral", 1),
    ("claude.ai", "referral"): (.8, "Referral", 1),
}
COUNTRIES = {"United Kingdom": 34, "United States": 22, "Canada": 12, "Germany": 9, "India": 8, "Australia": 7, "Sweden": 4}
DEVICES = {"mobile": 62, "desktop": 33, "tablet": 5}


@lru_cache(maxsize=None)
def visits(day: date) -> list[dict[str, Any]]:
    """One day of the site, the same on every run and in every report."""
    rng = random.Random(day.isoformat())
    age = (date.today() - day).days
    recent = age <= RECENT
    pages = [weight * (growth if recent else 1) for weight, _, _, growth in PAGES.values()]
    sources = [weight * (growth if recent else 1) * (max(0.4, 1.6 - age / 150) if sync.ai_source(source) else 1)
               for (source, _), (weight, _, growth) in SOURCES.items()]
    count = round(VISITS_PER_DAY * (0.72 if day.weekday() >= 5 else 1) * (1.1 - age / 1000) * rng.uniform(0.94, 1.06))
    found = []
    for page, (source, medium), country, device in zip(
            rng.choices(list(PAGES), pages, k=count), rng.choices(list(SOURCES), sources, k=count),
            rng.choices(list(COUNTRIES), COUNTRIES.values(), k=count), rng.choices(list(DEVICES), DEVICES.values(), k=count)):
        _, engaged_share, event_share, _ = PAGES[page]
        engaged = rng.random() < min(0.97, engaged_share * (1.15 if sync.ai_source(source) else 1))
        new = rng.random() < 0.68
        found.append({
            "date": day.strftime("%Y%m%d"), "landingPage": page, "country": country, "deviceCategory": device,
            "sessionSource": source, "sessionMedium": medium, "sessionDefaultChannelGroup": SOURCES[source, medium][1],
            "newVsReturning": "new" if new else "returning",
            "sessions": 1, "engagedSessions": int(engaged), "keyEvents": int(engaged and rng.random() < event_share),
            "totalUsers": 1, "activeUsers": 1, "newUsers": int(new), "screenPageViews": rng.randint(1, 4) if engaged else 1,
            "scrolledUsers": int(engaged and rng.random() < 0.6), "bounceRate": int(not engaged),
            "averageSessionDuration": rng.uniform(40, 330) if engaged else rng.uniform(1, 10),
            "userEngagementDuration": rng.uniform(20, 180) if engaged else rng.uniform(0, 6)})
    return found


def fetch_report(_token: str, *, property_id: str, dimensions: list[str], metrics: list[str],
                 start: str, end: str) -> list[dict[str, str]]:
    """Answers like fetch_report() in google_analytics_client.py: text values, one row per mix of dimensions."""
    groups: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    day, last = date.fromisoformat(start), min(date.fromisoformat(end), date.today() - timedelta(days=1))
    while day <= last:
        for visit in visits(day):
            groups[tuple(visit[d] for d in dimensions)].append(visit)
        day += timedelta(days=1)
    averages = ("bounceRate", "averageSessionDuration")
    return [{**dict(zip(dimensions, key)),
             **{m: str(sum(v[m] for v in group) / (len(group) if m in averages else 1)) for m in metrics}}
            for key, group in groups.items()]


def load(connect) -> int:
    """`connect` is a context manager that gives a connection and commits. Returns the rows saved."""
    remove(connect)
    with connect() as conn:
        cur = conn.cursor()
        store.save_properties(cur, [{"name": "accountSummaries/demo", "displayName": "Demo (made-up data)", "propertySummaries": [
            {"property": f"properties/{PROPERTY_ID}", "displayName": "Demo site"}]}])
        store.select_property(cur, PROPERTY_ID)
    # Outside a NousViz job there is nothing to report progress to.
    with mock.patch.multiple(sync, get_pg_conn=connect, fetch_report=fetch_report, check_cancelled=lambda: False,
                             heartbeat=lambda **_: None, log_event=lambda *_, **__: None):
        return sum(sync._sync_report(report, "demo", PROPERTY_ID)[0] for report in (sync.TRAFFIC, sync.ORGANIC))


def remove(connect) -> None:
    with connect() as conn:
        cur = conn.cursor()
        for table in ("ga_sessions_daily", "ga_seo_landing_daily", "ga_properties"):
            cur.execute(f"DELETE FROM {table} WHERE property_id = %s", (PROPERTY_ID,))
        for report in (sync.TRAFFIC, sync.ORGANIC):
            store.delete_state(cur, store.sync_key(report.name, PROPERTY_ID))


@contextlib.contextmanager
def _connect() -> Iterator[Any]:
    """The SDK only connects processes that NousViz starts, so this reads NousViz's .env."""
    import psycopg2
    from dotenv import dotenv_values
    env = dotenv_values(".env")
    if not env:
        sys.exit("Run this from the nousviz-app folder: no .env found here.")
    conn = psycopg2.connect(host=env.get("POSTGRES_HOST") or "localhost", port=env.get("POSTGRES_PORT") or 5432,
                            dbname=env.get("POSTGRES_DB") or "nousviz", user=env.get("POSTGRES_USER") or "nousviz",
                            password=env.get("POSTGRES_PASSWORD"))
    try:
        with conn:      # commits, or rolls back on an error
            yield conn
    finally:
        conn.close()


if __name__ == "__main__":
    if "--remove" in sys.argv:
        remove(_connect)
        print("Removed the demo. Choose your property on the Setup tab.")
    else:
        print(f"Loaded the demo: {load(_connect):,} rows. Open Google Analytics → Overview.")
