import json
from datetime import date

import pytest
import requests

from src import ingest


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload if payload is not None else {"features": []}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self._responses = iter(responses)
        self.calls = 0

    def get(self, *args, **kwargs):
        self.calls += 1
        return next(self._responses)


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(ingest.time, "sleep", lambda seconds: None)


def test_build_params_covers_one_day():
    params = ingest.build_params(date(2026, 12, 18), date(2026, 12, 19))
    assert params["starttime"] == "2026-12-18"
    assert params["endtime"] == "2026-12-19"
    assert params["format"] == "geojson"


def test_fetch_events_returns_payload():
    payload = {"features": [{"id": "a"}]}
    session = FakeSession([FakeResponse(200, payload)])
    assert ingest.fetch_events(date(2026, 12, 18), date(2026, 12, 19), session) == payload


def test_fetch_events_retries_then_succeeds():
    session = FakeSession([FakeResponse(503), FakeResponse(200, {"features": []})])
    ingest.fetch_events(date(2026, 12, 18), date(2026, 12, 19), session)
    assert session.calls == 2


def test_fetch_events_raises_after_max_retries():
    session = FakeSession([FakeResponse(503)] * ingest.MAX_RETRIES)
    with pytest.raises(RuntimeError):
        ingest.fetch_events(date(2026, 12, 18), date(2026, 12, 19), session)


def test_fetch_events_raises_when_api_limit_reached(monkeypatch):
    monkeypatch.setattr(ingest, "API_RECORD_LIMIT", 2)
    session = FakeSession([FakeResponse(200, {"features": [{}, {}]})])
    with pytest.raises(RuntimeError):
        ingest.fetch_events(date(2026, 12, 18), date(2026, 12, 19), session)


def test_save_raw_writes_local_file(monkeypatch, tmp_path):
    monkeypatch.setattr(ingest, "S3_BUCKET", None)
    monkeypatch.setattr(ingest, "LOCAL_RAW_DIR", tmp_path)
    location = ingest.save_raw({"features": []}, date(2026, 12, 18))
    assert json.loads((tmp_path / "dt=2026-12-18" / "events.json").read_text()) == {
        "features": []
    }
    assert location.endswith("events.json")