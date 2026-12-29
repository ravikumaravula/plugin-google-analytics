"""What the sync fetches and saves. Google is faked, Postgres is real."""

import contextlib
from datetime import date, timedelta

import google_analytics_client as google
import google_analytics_store as store
import pytest

TODAY = date.today()


@pytest.fixture
def sync(core, pg, monkeypatch):
    """sync() runs one sync. sync.visits / sync.organic: rows Google has, by day.
    sync.asked: the periods requested per report."""
    import google_analytics_auth as auth
    import google_analytics_sync as module

    store.save_properties(pg, [{"name": "accountSummaries/1", "propertySummaries": [
        {"property": "properties/111", "displayName": "Site"}, {"property": "properties/222", "displayName": "Blog"}]}])
    store.select_property(pg, "111")

    @contextlib.contextmanager
    def connect():
        yield type("Connection", (), {"cursor": lambda self: pg})()

    def fetch(_token, *, property_id, dimensions, metrics, start, end):
        report = "traffic" if "sessionSource" in dimensions else "organic"
        run.asked[report].append((date.fromisoformat(start), date.fromisoformat(end)))
        if report == "organic" and run.organic_error:
            raise google.GoogleAnalyticsError("incompatible", 400)
        rows = run.visits if report == "traffic" else run.organic
        blank = {**dict.fromkeys(dimensions, ""), **dict.fromkeys(metrics, "0")}
        return [{**blank, **row, "date": f"{day:%Y%m%d}"} for day, row in rows if start <= day.isoformat() <= end]

    monkeypatch.setattr(module, "get_pg_conn", connect)
    monkeypatch.setattr(module, "fetch_report", fetch)
    monkeypatch.setattr(module, "check_cancelled", lambda: run.stop_after is not None and len(run.asked["traffic"]) >= run.stop_after)
    monkeypatch.setattr(module, "heartbeat", lambda **k: None)
    monkeypatch.setattr(module, "log_event", lambda *a, **k: None)
    monkeypatch.setattr(auth, "fetch_access_token", lambda: "token")

    class Run:
        visits, organic, organic_error, stop_after = [], [], False, None
        asked = {"traffic": [], "organic": []}

        def __call__(self):
            self.asked = {"traffic": [], "organic": []}
            return module.GoogleAnalyticsSync().run()
    run = Run()
    return run


def saved(pg, columns, table="ga_sessions_daily"):
    pg.execute(f"SELECT {columns} FROM {table} ORDER BY 1, 2")
    return pg.fetchall()


def days_asked(run, report="traffic"):
    return run.asked[report][0][0], run.asked[report][-1][1]


def test_first_sync_loads_history_in_steps_without_gaps(sync):
    sync()
    asked = sync.asked["traffic"]
    assert days_asked(sync) == (TODAY - timedelta(days=190), TODAY) and len(asked) == 7
    assert all(later[0] == earlier[1] + timedelta(days=1) for earlier, later in zip(asked, asked[1:]))


def test_later_syncs_re_read_a_week(sync):
    sync(), sync()
    assert days_asked(sync) == days_asked(sync, "organic") == (TODAY - timedelta(days=7), TODAY)


def test_a_newly_selected_property_gets_its_own_history(sync, pg):
    sync()
    store.select_property(pg, "222")
    sync()
    assert days_asked(sync)[0] == TODAY - timedelta(days=190)


def test_a_stopped_sync_continues_where_it_was(sync, pg):
    sync.stop_after = 2
    assert sync()["cancelled"]
    reached = sync.asked["traffic"][-1][1]
    sync.stop_after = None
    sync()
    assert days_asked(sync)[0] == reached - timedelta(days=7)
    state = store.read_state(pg, store.sync_key("traffic", "111"))
    assert state["history_from"] == (TODAY - timedelta(days=190)).isoformat() and state["synced_to"] == TODAY.isoformat()


def test_rows_are_saved_with_their_ai_source(sync, pg):
    sync.visits = [(TODAY, {"landingPage": "/", "sessionSource": "chatgpt.com", "sessions": "3", "averageSessionDuration": "12.5"}),
                   (TODAY, {"landingPage": "/", "sessionSource": "google", "sessions": "4"})]
    assert sync()["rows_written"] == 2
    assert saved(pg, "session_source, sessions, llm_referrer_label, is_llm_referrer, average_session_duration::float") == [
        ("chatgpt.com", 3, "ChatGPT", True, 12.5), ("google", 4, "", False, 0.0)]


def test_page_referrer_is_not_requested():
    """It splits one session over several rows, which counts it more than once."""
    import google_analytics_sync as module
    assert "pageReferrer" not in module.TRAFFIC.dimensions


def test_revised_days_replace_the_old_rows(sync, pg):
    sync.visits = [(TODAY, {"landingPage": "/old", "sessions": "1"})]
    sync()
    sync.visits = [(TODAY, {"landingPage": "/new", "sessions": "2"})]
    sync()
    assert saved(pg, "landing_page, sessions") == [("/new", 2)]


def test_very_long_paths_fit_the_index_and_keep_their_numbers(sync, pg):
    import hashlib
    noise = "".join(hashlib.sha256(str(i).encode()).hexdigest() for i in range(200))   # can't be compressed
    sync.visits = [(TODAY, {"landingPage": f"/{noise}{end}", "sessions": n, "averageSessionDuration": seconds})
                   for end, n, seconds in (("a", "1", "10"), ("b", "3", "50"))]
    sync()
    [(page, sessions, seconds)] = saved(pg, "landing_page, sessions, average_session_duration::float")
    assert len(page) == 500 and (sessions, seconds) == (4, 40.0)


def test_an_organic_failure_does_not_lose_the_rest(sync, pg):
    sync.visits, sync.organic_error = [(TODAY, {"sessions": "1"})], True
    assert sync()["organic_failed"]
    assert len(saved(pg, "date, sessions")) == 1
    assert store.read_state(pg, store.ORGANIC_ERROR) and store.read_state(pg, store.sync_key("organic", "111")) is None
    sync.organic_error = False
    sync()
    assert days_asked(sync, "organic")[0] == TODAY - timedelta(days=190), "the missed history is loaded"
    assert store.read_state(pg, store.ORGANIC_ERROR) is None


def test_no_property_selected(sync, pg):
    pg.execute("UPDATE ga_properties SET is_selected = false")
    with pytest.raises(RuntimeError, match="Setup tab"):
        sync()


@pytest.mark.parametrize("missing", ["client_id", "client_secret", "google_refresh_token"])
def test_not_connected(core, monkeypatch, missing):
    import google_analytics_auth as auth
    values = {"client_id": "i", "client_secret": "s", "google_refresh_token": "r", missing: None}
    monkeypatch.setattr(core.sdk.settings, "get_connection_field", lambda _slug, name, default=None: values.get(name))
    monkeypatch.setattr(core.sdk, "get_credential", lambda _slug, name: values.get(name))
    with pytest.raises(auth.NotConnected, match="Setup tab"):
        auth.fetch_access_token()
