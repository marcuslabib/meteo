"""Client for the Open-Meteo ensemble API."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pandas as pd
import requests
import requests_cache
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from meteogram.ensemble import Ensemble, parse
from meteogram.solar import midnight_hour

ENSEMBLE_URL = "https://ensemble-api.open-meteo.com/v1/ensemble"
META_URL = "https://ensemble-api.open-meteo.com/data/{domain}/static/meta.json"

DEFAULT_MODELS = (
    "dwd_icon_d2_eps_native",
    "ecmwf_ifs_europe_ensemble",
)

# API model -> data domain whose meta.json describes the run the API serves. Models not
# listed use their own name. Some same-named domains stopped updating (dwd_icon_d2_eps in
# 2026-10) while the API derives the model from another one, hence the explicit entries
# and the staleness check in fetch_run_times.
RUN_DOMAINS = {
    "dwd_icon_d2_eps": "dwd_icon_d2_eps_native",
    "ecmwf_ifs_europe_ensemble": "ecmwf_ifs_europe_ensemble_mean",
}
STALE_AFTER_UPDATE_INTERVALS = 3

CACHE_SECONDS = 3600


class OpenMeteoError(RuntimeError):
    pass


def make_session(cache_dir: Path | None = Path(".cache")) -> requests.Session:
    """HTTP session with retries; responses are cached on disk unless ``cache_dir`` is None."""
    if cache_dir is None:
        session = requests.Session()
    else:
        session = requests_cache.CachedSession(
            str(cache_dir / "open-meteo"), expire_after=CACHE_SECONDS
        )
    retry = Retry(total=5, backoff_factor=0.2, status_forcelist=(429, 500, 502, 503, 504))
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def window_start(longitude: float, now: pd.Timestamp | None = None) -> pd.Timestamp:
    """The last time it was about solar midnight at ``longitude``, as a full UTC hour.

    A forecast that starts there begins in the middle of a night wherever the location is.
    """
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    start = now.tz_convert("UTC").normalize() + pd.Timedelta(hours=midnight_hour(longitude))
    return start if start <= now else start - pd.Timedelta(days=1)


def build_params(
    latitude: float,
    longitude: float,
    variables: Sequence[str],
    models: Sequence[str],
    forecast_days: int,
    now: pd.Timestamp | None = None,
) -> dict[str, Any]:
    """Request for ``forecast_days`` whole days from ``window_start`` on."""
    start = window_start(longitude, now)
    end = start + pd.Timedelta(days=forecast_days, hours=-1)
    return {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": ",".join(variables),
        "models": ",".join(models),
        "start_hour": f"{start:%Y-%m-%dT%H:%M}",
        "end_hour": f"{end:%Y-%m-%dT%H:%M}",
        # Steps at full UTC hours. A local zone would put them at full local hours, which
        # are half UTC hours in zones such as Asia/Kolkata.
        "timezone": "GMT",
        "timeformat": "unixtime",
    }


def fetch(params: dict[str, Any], session: requests.Session | None = None) -> dict[str, Any]:
    session = session or make_session()
    response = session.get(ENSEMBLE_URL, params=params, timeout=60)
    try:
        payload = response.json()
    except ValueError:
        response.raise_for_status()
        raise
    if isinstance(payload, dict) and payload.get("error"):
        raise OpenMeteoError(payload.get("reason", "unknown error"))
    response.raise_for_status()
    return payload


def fetch_run_times(
    models: Sequence[str],
    session: requests.Session | None = None,
    now: pd.Timestamp | None = None,
) -> dict[str, pd.Timestamp]:
    """Initialisation time (UTC) of the latest run per model, where it can be determined.

    Seamless blends combine several runs and are left out, as are models whose metadata
    is missing, unreadable or stale.
    """
    session = session or make_session()
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    runs = {}
    for model in models:
        if "seamless" in model:
            continue
        domain = RUN_DOMAINS.get(model, model)
        try:
            response = session.get(META_URL.format(domain=domain), timeout=20)
            if response.status_code != 200:
                continue
            meta = response.json()
            available = pd.Timestamp(meta["last_run_availability_time"], unit="s", tz="UTC")
            initialised = pd.Timestamp(meta["last_run_initialisation_time"], unit="s", tz="UTC")
            interval = pd.Timedelta(seconds=meta.get("update_interval_seconds", 6 * 3600))
        except (requests.RequestException, ValueError, KeyError, TypeError):
            continue
        if now - available <= STALE_AFTER_UPDATE_INTERVALS * interval:
            runs[model] = initialised
    return runs


def fetch_ensemble(
    latitude: float,
    longitude: float,
    variables: Sequence[str],
    models: Sequence[str],
    forecast_days: int,
    session: requests.Session | None = None,
) -> tuple[dict[str, Any], dict[str, Any], Ensemble]:
    """Download and parse one location, with run times; returns (params, payload, ensemble)."""
    session = session or make_session()
    params = build_params(latitude, longitude, variables, models, forecast_days)
    payload = fetch(params, session)
    ensemble = parse(payload, variables, models)
    ensemble.runs = fetch_run_times(ensemble.models, session)
    return params, payload, ensemble


def save_response(
    path: Path,
    params: dict[str, Any],
    payload: dict[str, Any],
    runs: dict[str, pd.Timestamp] | None = None,
    credit: str | None = None,
) -> None:
    """Store the response with its request (and run times), so it can be re-plotted offline.

    ``credit`` is kept beside them for whoever receives the file; loading ignores it.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    saved = {
        "request": params,
        "response": payload,
        "runs": {model: int(when.timestamp()) for model, when in (runs or {}).items()},
    }
    if credit is not None:
        saved["credit"] = credit
    path.write_text(json.dumps(saved))


def load_response(
    path: Path,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, pd.Timestamp]]:
    saved = json.loads(path.read_text())
    if "request" not in saved or "response" not in saved:
        raise ValueError(f"{path} was not written by --save-raw (missing request/response)")
    runs = {
        model: pd.Timestamp(seconds, unit="s", tz="UTC")
        for model, seconds in saved.get("runs", {}).items()
    }
    return saved["request"], saved["response"], runs
