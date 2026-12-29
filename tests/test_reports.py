"""The numbers behind the tabs, on a real Postgres (see the `pg` fixture)."""

from datetime import date, timedelta

import google_analytics_reports as reports
import google_analytics_store as store
import pytest

YESTERDAY = date.today() - timedelta(days=1)


@pytest.fixture
def site(pg):
    """Property 111, 7-day periods: this one has 100 sessions (20 from ChatGPT), the one before 50 (5)."""
    store.save_properties(pg, [{"name": "accountSummaries/1", "displayName": "A", "propertySummaries": [
        {"property": "properties/111", "displayName": "Site"}, {"property": "properties/222", "displayName": "Blog"}]}])
    store.select_property(pg, "111")

    def visits(days_ago, sessions, engaged, key_events=0, source="google", ai="", page="/", country="Malta",
               seconds=10, property_id="111", medium="organic"):
        return dict(property_id=property_id, date=YESTERDAY - timedelta(days=days_ago), landing_page=page, country=country,
                    device_category="mobile", session_source=source, session_medium=medium, sessions=sessions, engaged_sessions=engaged,
                    key_events=key_events, average_session_duration=seconds, is_llm_referrer=bool(ai), llm_referrer_label=ai,
                    bounce_rate=0.99)   # stored value is not trusted
    save(pg, [
        visits(0, 60, 30, 6, seconds=20), visits(6, 20, 10, page="/b", country="Spain"),
        visits(1, 20, 16, 4, source="chatgpt.com", ai="ChatGPT", page="/b", seconds=40, medium="referral"),
        visits(7, 45, 9), visits(13, 5, 1, source="chatgpt.com", ai="ChatGPT", medium="referral")])
    save(pg, [visits(0, 1000, 1000, property_id="222")], "222")
    return pg


def save(pg, rows, property_id="111", table="ga_sessions_daily"):
    days = [r["date"] for r in rows]
    store.replace_days(pg, table, rows, property_id, min(days), max(days))


def report(pg, view, days=7, traffic="all"):
    return reports.build(pg, view, days, traffic)


def test_period_and_totals_are_for_the_selected_property_only(site):
    r = report(site, "overview")
    assert r["property"] == {"property_id": "111", "property_name": "Site"}
    assert r["period"] == {"start": YESTERDAY - timedelta(days=6), "end": YESTERDAY, "compared": True}
    t = r["totals"]
    assert (t["sessions"], t["previous"]["sessions"]) == (100, 50)
    assert (t["engagement_rate"], t["bounce_rate"], t["conversion_rate"]) == (56.0, 44.0, 10.0)
    assert (t["ai_share"], t["previous"]["ai_share"]) == (20.0, 10.0)
    assert t["avg_duration"] == 22.0   # (60*20 + 20*10 + 20*40) / 100


def test_traffic_filter(site):
    ai, other = report(site, "overview", traffic="ai"), report(site, "overview", traffic="other")
    assert (ai["totals"]["sessions"], other["totals"]["sessions"]) == (20, 80)
    assert ai["totals"]["ai_share"] == other["totals"]["ai_share"] == 20.0, "always a share of all traffic"
    assert [s["name"] for s in ai["sources"]] == ["chatgpt.com"]


def test_breakdowns_carry_the_previous_period(site):
    r = report(site, "overview")
    assert [(p["name"], p["sessions"], p["previous_sessions"]) for p in r["pages"]] == [("/", 60, 50), ("/b", 40, 0)]


def test_daily_has_every_day_even_without_visits(site):
    daily = report(site, "overview")["daily"]
    assert [d["date"] for d in daily] == [YESTERDAY - timedelta(days=n) for n in range(6, -1, -1)]
    assert daily[-1] == {"date": YESTERDAY, "ai": 0, "other": 60} and daily[-2]["ai"] == 20 and daily[1]["other"] == 0


def test_ai_view(site):
    r = report(site, "ai")
    assert r["totals"]["sessions"] == 20 and r["totals"]["ai_share"] == 20.0
    assert [(s["name"], s["sessions"], s["previous_sessions"]) for s in r["sources"]] == [("ChatGPT", 20, 5)]
    assert [(p["name"], p["source"], p["sessions"]) for p in r["pages"]] == [("/b", "ChatGPT", 20)]
    assert r["daily"][-2] == {"date": YESTERDAY - timedelta(days=1), "ChatGPT": 20}


def test_audience_view(site):
    r = report(site, "audience")
    assert [(c["name"], c["sessions"], c["ai_share"]) for c in r["countries"]] == [("Malta", 80, 25.0), ("Spain", 20, 0.0)]
    assert [(d["name"], d["sessions"]) for d in r["devices"]] == [("mobile", 100)]


def test_organic_pages_come_from_the_search_report(site):
    def visits(channel, status, sessions):
        return dict(property_id="111", date=YESTERDAY, landing_page="/", channel_group=channel, device_category="mobile",
                    new_vs_returning=status, sessions=sessions, engaged_sessions=sessions // 2, key_events=1,
                    user_engagement_duration=sessions * 30, scrolled_users=sessions // 4, total_users=sessions)
    save(site, [visits("Organic Search", "new", 60), visits("Organic Search", "returning", 20), visits("Direct", "new", 500)],
         table="ga_seo_landing_daily")
    r = report(site, "pages", traffic="organic")
    t = r["totals"]
    assert (t["sessions"], t["returning_share"], t["scroll_rate"], t["avg_duration"]) == (80, 25.0, 25.0, 30.0)
    assert [(p["name"], p["sessions"], p["scroll_rate"]) for p in r["pages"]] == [("/", 80, 25.0)]


def test_organic_pages_have_their_own_daily_chart(site):
    save(site, [dict(property_id="111", date=YESTERDAY, landing_page="/", channel_group=channel, sessions=sessions)
                for channel, sessions in (("Organic Search", 60), ("Direct", 500))], table="ga_seo_landing_daily")
    daily = report(site, "pages", traffic="organic")["daily"]
    assert len(daily) == 7 and daily[-1] == {"date": YESTERDAY, "organic": 60} and daily[0]["organic"] == 0


def test_sources_are_split_by_medium(site):
    save(site, [dict(property_id="111", date=YESTERDAY - timedelta(days=2), session_source="google", session_medium="cpc", sessions=30)])
    assert [(s["name"], s["source"], s["sessions"]) for s in report(site, "overview")["sources"]] == [
        ("google", "organic", 80), ("google", "cpc", 30), ("chatgpt.com", "referral", 20)]


def test_what_changed_lists_rises_then_drops(site):
    def day(days_ago, **pages):
        return [dict(property_id="111", date=YESTERDAY - timedelta(days=days_ago), landing_page=f"/{name}", session_source=name,
                     sessions=sessions) for name, sessions in pages.items()]
    # Replaces both periods, up to the oldest day given.
    save(site, day(0, up=90, same=5) + day(5, down=10) + day(7, up=10, same=5, gone=40) + day(13, down=30))
    changes = {by: [(r["name"], r["sessions"], r["previous_sessions"]) for r in rows]
               for by, rows in report(site, "overview")["changes"].items()}
    assert changes == {
        "pages": [("/up", 90, 10), ("/down", 10, 30), ("/gone", 0, 40)],
        "sources": [("up", 90, 10), ("down", 10, 30), ("gone", 0, 40)]}


def test_what_changed_needs_the_period_before(site):
    assert report(site, "overview", days=28)["changes"] is None


def test_ai_visitors_are_compared_with_the_others(site):
    others = report(site, "ai")["others"]
    assert (others["sessions"], others["engagement_rate"], others["avg_duration"]) == (80, 50.0, 17.5)


@pytest.mark.parametrize("view, of, name", [("pages", "pages_by_source", "/b"), ("audience", "countries_by_source", "Malta")])
def test_pages_and_countries_by_source(site, view, of, name):
    rows = {(r["name"], r["source"]): r["sessions"] for r in report(site, view)[of]}
    assert rows[name, "chatgpt.com"] == 20 and (name, "google") in rows
    assert [(r["name"], r["source"]) for r in report(site, view, traffic="ai")[of]] == [(name, "ChatGPT")]


def test_organic_has_no_sources_to_split_by(site):
    assert "pages_by_source" not in report(site, "pages", traffic="organic")


def page(name, sessions, engagement, conversion):
    return {"name": name, "sessions": sessions, "engagement_rate": engagement, "conversion_rate": conversion,
            "key_events": round(sessions * conversion / 100)}


AVERAGE = {"engagement_rate": 60.0, "conversion_rate": 2.0}


def test_pages_to_work_on():
    advice = reports.pages_to_work_on([
        page("/busy", 9000, 65, 2.0), page("/leave", 1000, 40, 3.0), page("/leave-more", 3000, 50, 0.0),
        page("/read-only", 2000, 70, 1.0), page("/gem", 200, 80, 5.0)], AVERAGE)
    assert [(p["name"], p["gain"]) for p in advice["leaving"]] == [("/leave-more", 300), ("/leave", 200)]
    assert [(p["name"], p["gain"]) for p in advice["not_acting"]] == [("/read-only", 20)]
    assert [p["name"] for p in advice["promote"]] == ["/gem"]


@pytest.mark.parametrize("quiet", [
    page("/few-visits", 49, 0, 0.0), page("/small-gain", 50, 52, 2.0), page("/near-average", 3000, 57, 1.9), page("/lucky", 60, 90, 6.0),
    page("(not set)", 5000, 10, 0.0), page("", 5000, 10, 0.0)])
def test_noise_is_not_advice(quiet):
    assert reports.pages_to_work_on([page("/busy", 9000, 65, 2.0), quiet], AVERAGE) == {"leaving": [], "not_acting": [], "promote": []}


def test_pages_view_gives_advice(site):
    save(site, [dict(property_id="111", date=YESTERDAY - timedelta(days=3), landing_page="/weak", sessions=200, engaged_sessions=20)])
    assert [p["name"] for p in report(site, "pages")["advice"]["leaving"]] == ["/weak"]


def test_no_comparison_without_the_history(site):
    r = report(site, "overview", days=28)
    assert not r["period"]["compared"] and r["totals"]["previous"] is None
    assert all(p["previous_sessions"] is None for p in r["pages"])


def test_a_quiet_start_still_compares_when_it_was_synced(site):
    store.save_state(site, store.sync_key("traffic", "111"), {"history_from": (YESTERDAY - timedelta(days=60)).isoformat()})
    assert report(site, "overview", days=28)["period"]["compared"]


@pytest.mark.parametrize("view", reports.VIEWS)
def test_nothing_synced_yet(site, view):
    store.save_properties(site, [{"name": "accountSummaries/1", "propertySummaries": [{"property": "properties/333", "displayName": "New"}]}])
    store.select_property(site, "333")
    assert report(site, view) == {"property": {"property_id": "333", "property_name": "New"}, "period": None}


def test_no_property_selected(pg):
    assert report(pg, "overview") == {"property": None, "period": None}


def test_today_is_left_out(site):
    save(site, [dict(property_id="111", date=date.today(), sessions=9)])
    assert report(site, "overview")["period"]["end"] == YESTERDAY
