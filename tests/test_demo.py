"""The demo data: complete enough to show every report, and never in the way of real data."""

import contextlib
import importlib.util
from types import SimpleNamespace

import google_analytics_reports as reports
import google_analytics_store as store
import pytest
from conftest import ROOT


@pytest.fixture
def demo(core):      # `core` provides nousviz_sdk
    spec = importlib.util.spec_from_file_location("ga_demo", ROOT / "demo" / "load.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_load_shows_every_report_and_remove_keeps_real_data(demo, pg, monkeypatch):
    monkeypatch.setattr(demo.sync, "HISTORY_DAYS", 60)      # two periods of 28 days; a full load is slow
    @contextlib.contextmanager
    def connect():
        yield SimpleNamespace(cursor=lambda: pg)

    store.save_properties(pg, [{"name": "accountSummaries/1", "propertySummaries": [{"property": "properties/111", "displayName": "Real"}]}])
    pg.execute("INSERT INTO ga_sessions_daily (property_id, date, sessions) VALUES ('111', CURRENT_DATE - 1, 7)")

    assert demo.load(connect) == demo.load(connect), "loading twice replaces the demo"
    overview = reports.build(pg, "overview", 28, "all")
    assert overview["property"]["property_name"] == "Demo site" and overview["period"]["compared"]
    changes = {r["name"]: r["sessions"] - r["previous_sessions"] for r in overview["changes"]["pages"]}
    assert changes["/guides/blackjack-strategy"] > 0 > changes["/reviews/royal-spin"]
    for traffic in ("all", "organic"):
        assert all(reports.build(pg, "pages", 28, traffic)["advice"].values()), "each list has a page"
    assert len(reports.build(pg, "ai", 28, "all")["sources"]) == 5

    demo.remove(connect)
    pg.execute("SELECT (SELECT count(*) FROM ga_seo_landing_daily), (SELECT count(*) FROM ga_sync_state), "
               "(SELECT sum(sessions) FROM ga_sessions_daily), (SELECT string_agg(property_id, ',') FROM ga_properties)")
    assert pg.fetchone() == (0, 0, 7, "111")
