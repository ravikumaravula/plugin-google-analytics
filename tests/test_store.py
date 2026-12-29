"""Writes to our tables, on a real Postgres (see the `pg` fixture)."""

from datetime import date

import google_analytics_store as store

SUMMARIES = [{"name": "accountSummaries/1", "displayName": "Example", "propertySummaries": [
    {"property": "properties/111", "displayName": "Site"}, {"property": "properties/222", "displayName": "Blog"},
    {"property": ""}]}]


def test_properties_are_saved_and_renamed(pg):
    assert store.save_properties(pg, SUMMARIES) == 2
    store.select_property(pg, "111")
    SUMMARIES[0]["propertySummaries"][0]["displayName"] = "New name"
    assert store.save_properties(pg, SUMMARIES * 2) == 2, "the same property twice is one property"
    listed = {p["property_id"]: p for p in store.list_properties(pg)}
    assert listed["111"]["property_name"] == "New name" and listed["111"]["is_selected"]
    assert store.save_properties(pg, []) == 0


def test_one_property_is_selected(pg):
    store.save_properties(pg, SUMMARIES)
    assert store.selected_property(pg) is None
    assert store.select_property(pg, "111")["property_id"] == "111"
    store.select_property(pg, "222")
    assert store.selected_property(pg)["property_id"] == "222"


def test_an_unknown_property_keeps_the_selection(pg):
    store.save_properties(pg, SUMMARIES)
    store.select_property(pg, "111")
    assert store.select_property(pg, "999") is None
    assert store.selected_property(pg)["property_id"] == "111"


def day(n, property_id="111", **values):
    return {"property_id": property_id, "date": date(2026, 1, n), "landing_page": "/", "sessions": 1, **values}


def saved(pg):
    pg.execute("SELECT property_id, date, landing_page, sessions FROM ga_sessions_daily ORDER BY 1, 2, 3")
    return [(p, d.day, page, s) for p, d, page, s in pg.fetchall()]


def test_replacing_days_removes_what_google_no_longer_reports(pg):
    january = (date(2026, 1, 2), date(2026, 1, 3))
    store.replace_days(pg, "ga_sessions_daily", [day(1), day(2), day(2, landing_page="/gone"), day(3)],
                       "111", date(2026, 1, 1), date(2026, 1, 3))
    store.replace_days(pg, "ga_sessions_daily", [day(2, property_id="222")], "222", *january)
    store.replace_days(pg, "ga_sessions_daily", [day(2, sessions=5)], "111", *january)
    assert saved(pg) == [("111", 1, "/", 1), ("111", 2, "/", 5), ("222", 2, "/", 1)]


def test_an_empty_answer_does_not_wipe_saved_days(pg):
    days = (date(2026, 1, 1), date(2026, 1, 1))
    store.replace_days(pg, "ga_sessions_daily", [day(1)], "111", *days)
    assert store.replace_days(pg, "ga_sessions_daily", [], "111", *days) == 0
    assert saved(pg) == [("111", 1, "/", 1)]


def test_state(pg):
    assert store.read_state(pg, "k") is None
    store.save_state(pg, "k", {"a": 1})
    store.save_state(pg, "k", {"a": 2})
    assert store.read_state(pg, "k") == {"a": 2}
    store.delete_state(pg, "k")
    assert store.read_state(pg, "k") is None
