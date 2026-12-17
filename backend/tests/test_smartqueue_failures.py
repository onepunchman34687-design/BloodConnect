"""SmartQueue failure handling: missing key, bounded retries, safe logs."""

import logging
from urllib.error import HTTPError, URLError

from app.integrations import smartqueue


def test_smartqueue_is_skipped_without_an_api_key(app, monkeypatch):
    monkeypatch.setitem(app.config, "SMARTQUEUE_URL", "http://smartqueue.test")
    monkeypatch.setitem(app.config, "SMARTQUEUE_API_KEY", "")

    def must_not_call(*args, **kwargs):
        raise AssertionError("SmartQueue must not be called without a key")

    monkeypatch.setattr(smartqueue, "urlopen", must_not_call)
    with app.app_context():
        assert smartqueue._post("/api/integration/tokens", {"full_name": "Asha"}) is None


def test_smartqueue_retries_temporary_http_failure_then_gives_up(
    app, monkeypatch, caplog
):
    calls = []
    sleeps = []

    def fake_urlopen(request, timeout):
        calls.append(timeout)
        raise HTTPError(request.full_url, 503, "Unavailable", hdrs=None, fp=None)

    monkeypatch.setitem(app.config, "SMARTQUEUE_URL", "http://smartqueue.test")
    monkeypatch.setitem(app.config, "SMARTQUEUE_API_KEY", "secret-key-1234567890")
    monkeypatch.setitem(app.config, "SMARTQUEUE_MAX_ATTEMPTS", 2)
    monkeypatch.setitem(app.config, "SMARTQUEUE_TIMEOUT_SECONDS", 2)
    monkeypatch.setattr(smartqueue, "urlopen", fake_urlopen)
    monkeypatch.setattr(smartqueue.time, "sleep", lambda seconds: sleeps.append(seconds))

    with caplog.at_level(logging.WARNING, logger="app.integrations.smartqueue"):
        with app.app_context():
            result = smartqueue._post(
                "/api/integration/tokens",
                {"full_name": "Asha Rao", "phone": "9876543210"},
            )

    assert result is None
    assert len(calls) == 2
    assert calls == [2, 2]
    assert len(sleeps) == 1
    assert "secret-key-1234567890" not in caplog.text
    assert "9876543210" not in caplog.text
    assert "Asha Rao" not in caplog.text


def test_smartqueue_does_not_retry_a_client_error(app, monkeypatch):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(1)
        raise HTTPError(request.full_url, 400, "Bad request", hdrs=None, fp=None)

    monkeypatch.setitem(app.config, "SMARTQUEUE_URL", "http://smartqueue.test")
    monkeypatch.setitem(app.config, "SMARTQUEUE_API_KEY", "secret-key-1234567890")
    monkeypatch.setitem(app.config, "SMARTQUEUE_MAX_ATTEMPTS", 3)
    monkeypatch.setattr(smartqueue, "urlopen", fake_urlopen)

    with app.app_context():
        assert smartqueue._post("/api/integration/tokens", {}) is None
    assert len(calls) == 1


def test_smartqueue_retries_a_network_error_then_succeeds(app, monkeypatch):
    calls = []

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, limit):
            return b'{"token": {"token_number": "T-0042"}}'

    def fake_urlopen(request, timeout):
        calls.append(1)
        if len(calls) == 1:
            raise URLError("temporary network failure")
        return FakeResponse()

    monkeypatch.setitem(app.config, "SMARTQUEUE_URL", "http://smartqueue.test")
    monkeypatch.setitem(app.config, "SMARTQUEUE_API_KEY", "secret-key-1234567890")
    monkeypatch.setitem(app.config, "SMARTQUEUE_MAX_ATTEMPTS", 2)
    monkeypatch.setattr(smartqueue, "urlopen", fake_urlopen)
    monkeypatch.setattr(smartqueue.time, "sleep", lambda seconds: None)

    with app.app_context():
        result = smartqueue._post("/api/integration/tokens", {})
    assert result == {"token": {"token_number": "T-0042"}}
    assert len(calls) == 2
