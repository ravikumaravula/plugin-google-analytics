"""Calls to Google: paging, retries and errors. `requests` is faked."""

from types import SimpleNamespace

import google_analytics_client as google
import pytest
import requests


@pytest.fixture
def web(monkeypatch):
    """web.replies: what Google answers, in order. web.sent / web.slept: what we did."""
    state = SimpleNamespace(replies=[], sent=[], slept=[])

    def request(method, url, **kwargs):
        state.sent.append(kwargs)
        reply = state.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        status, body, *headers = reply
        return SimpleNamespace(status_code=status, text=str(body), json=lambda: body, headers=headers[0] if headers else {})
    monkeypatch.setattr(google.requests, "request", request)
    monkeypatch.setattr(google.time, "sleep", state.slept.append)
    return state


def rows(*names):
    return {"rows": [{"dimensionValues": [{"value": n}], "metricValues": [{"value": "1"}]} for n in names]}


def fetch():
    return google.fetch_report("token", property_id="111", dimensions=["country"], metrics=["sessions"],
                               start="2026-01-01", end="2026-01-31")


def test_reads_every_page(web, monkeypatch):
    monkeypatch.setattr(google, "PAGE_SIZE", 2)
    web.replies = [(200, rows("a", "b")), (200, rows("c", "d")), (200, {})]
    assert fetch() == [{"country": c, "sessions": "1"} for c in "abcd"]
    assert [s["json"]["offset"] for s in web.sent] == ["0", "2", "4"]
    assert web.sent[0]["json"]["orderBys"], "pages must come in a fixed order"


@pytest.mark.parametrize("failure", [(429, {}), (503, {}), requests.ConnectionError("reset"), requests.Timeout()])
def test_retries_temporary_failures(web, failure):
    web.replies = [failure, failure, (200, rows("a"))]
    assert len(fetch()) == 1 and len(web.slept) == 2


@pytest.mark.parametrize("header, wait", [("7", 7), ("9999", google.MAX_WAIT), ("Wed, 21 Oct 2026 07:28:00 GMT", 2), ("-5", 2)])
def test_retry_after(web, header, wait):
    web.replies = [(429, {}, {"Retry-After": header}), (200, rows("a"))]
    fetch()
    assert web.slept == [wait]


def test_gives_up_in_the_end(web):
    web.replies = [(503, "down")] * 10
    with pytest.raises(google.GoogleAnalyticsError) as error:
        fetch()
    assert error.value.status_code == 503 and len(web.sent) == 4


def test_a_refusal_is_not_retried(web):
    web.replies = [(403, "no access")]
    with pytest.raises(google.GoogleAnalyticsError):
        fetch()
    assert len(web.sent) == 1


def test_lists_accounts_from_every_page(web):
    web.replies = [(200, {"accountSummaries": [{"name": "a"}], "nextPageToken": "t"}), (200, {"accountSummaries": [{"name": "b"}]})]
    assert [a["name"] for a in google.list_account_summaries("token")] == ["a", "b"]
    assert web.sent[1]["params"]["pageToken"] == "t"
