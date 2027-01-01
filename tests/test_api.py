import json

import pandas as pd
import pytest
import requests

from meteogram import api


class FakeSession:
    def __init__(self, status: int, body: bytes):
        self.status, self.body = status, body
        self.calls = []

    def get(self, url, params, timeout):
        self.calls.append((url, params))
        response = requests.Response()
        response.status_code = self.status
        response._content = self.body
        return response


def test_build_params_joins_lists_and_requests_unix_time_at_utc_hours():
    params = api.build_params(50.9, 6.9, ["temperature_2m", "precipitation"], ["a", "b"], 3)
    assert params["hourly"] == "temperature_2m,precipitation"
    assert params["models"] == "a,b"
    assert params["timeformat"] == "unixtime"
    assert params["timezone"] == "GMT"


@pytest.mark.parametrize(
    ("longitude", "start", "end"),
    [
        (6.9, "2026-12-11T00:00", "2026-12-13T23:00"),
        (-74.0, "2026-12-11T05:00", "2026-12-14T04:00"),
        (77.2, "2026-12-10T19:00", "2026-12-13T18:00"),
    ],
)
def test_build_params_asks_for_whole_days_from_the_last_solar_midnight(longitude, start, end):
    now = pd.Timestamp("2026-12-11 13:59", tz="Europe/Berlin")
    params = api.build_params(50.9, longitude, ["temperature_2m"], ["a"], 3, now=now)
    assert (params["start_hour"], params["end_hour"]) == (start, end)
    assert "forecast_days" not in params


def test_window_starts_at_the_solar_midnight_hour_itself():
    at_the_hour = pd.Timestamp("2026-12-11 19:00", tz="UTC")
    assert api.window_start(77.2, at_the_hour) == at_the_hour
    just_before = at_the_hour - pd.Timedelta(minutes=1)
    assert api.window_start(77.2, just_before) == at_the_hour - pd.Timedelta(days=1)


def test_fetch_returns_payload():
    session = FakeSession(200, b'{"hourly": {"time": []}}')
    assert api.fetch({"x": 1}, session) == {"hourly": {"time": []}}
    assert session.calls == [(api.ENSEMBLE_URL, {"x": 1})]


def test_fetch_raises_api_reason():
    session = FakeSession(400, b'{"error": true, "reason": "Invalid model"}')
    with pytest.raises(api.OpenMeteoError, match="Invalid model"):
        api.fetch({}, session)


def test_fetch_raises_http_error_for_non_json_body():
    with pytest.raises(requests.HTTPError):
        api.fetch({}, FakeSession(502, b"<html>bad gateway</html>"))


def test_saved_response_round_trips_with_run_times(tmp_path):
    path = tmp_path / "nested" / "raw.json"
    runs = {"a": pd.Timestamp("2026-12-11 06:00", tz="UTC")}
    api.save_response(path, {"models": "a"}, {"hourly": {}}, runs)
    assert api.load_response(path) == ({"models": "a"}, {"hourly": {}}, runs)


def test_saved_response_keeps_the_credit_and_loads_without_it(tmp_path):
    path = tmp_path / "raw.json"
    api.save_response(path, {}, {}, credit="Weather data by Open-Meteo.com (CC BY 4.0)")
    assert json.loads(path.read_text())["credit"] == "Weather data by Open-Meteo.com (CC BY 4.0)"
    assert api.load_response(path) == ({}, {}, {})


def test_saved_response_without_run_times_loads(tmp_path):
    path = tmp_path / "raw.json"
    path.write_text(json.dumps({"request": {}, "response": {}}))
    assert api.load_response(path) == ({}, {}, {})


def test_load_rejects_bare_payload(tmp_path):
    path = tmp_path / "raw.json"
    path.write_text(json.dumps({"hourly": {}}))
    with pytest.raises(ValueError, match="--save-raw"):
        api.load_response(path)


NOW = pd.Timestamp("2026-12-11 12:00", tz="UTC")
HOUR = 3600


def meta(initialised: pd.Timestamp, available: pd.Timestamp, interval_h: int = 6) -> bytes:
    return json.dumps(
        {
            "last_run_initialisation_time": int(initialised.timestamp()),
            "last_run_availability_time": int(available.timestamp()),
            "update_interval_seconds": interval_h * HOUR,
        }
    ).encode()


class MetaSession:
    def __init__(self, bodies: dict[str, tuple[int, bytes]]):
        self.bodies = bodies
        self.urls = []

    def get(self, url, timeout):
        self.urls.append(url)
        domain = url.split("/data/")[1].split("/")[0]
        status, body = self.bodies.get(domain, (404, b"Not Found"))
        response = requests.Response()
        response.status_code = status
        response._content = body
        return response


def test_run_times_use_mapped_domains_and_skip_stale_missing_and_seamless():
    fresh = meta(NOW - pd.Timedelta(hours=6), NOW - pd.Timedelta(hours=2))
    session = MetaSession(
        {
            "dwd_icon_d2_eps_native": (200, fresh),
            "ukmo_global_ensemble_20km": (200, fresh),
            "dwd_icon_eps": (200, meta(NOW - pd.Timedelta(days=60), NOW - pd.Timedelta(days=60))),
            "broken": (200, b"{}"),
        }
    )
    runs = api.fetch_run_times(
        [
            "dwd_icon_d2_eps",
            "ukmo_global_ensemble_20km",
            "dwd_icon_eps",
            "broken",
            "unknown_model",
            "icon_seamless_eps",
        ],
        session,
        now=NOW,
    )
    assert runs == {
        "dwd_icon_d2_eps": NOW - pd.Timedelta(hours=6),
        "ukmo_global_ensemble_20km": NOW - pd.Timedelta(hours=6),
    }
    assert not any("seamless" in url for url in session.urls)
    assert any("/data/dwd_icon_d2_eps_native/" in url for url in session.urls)
