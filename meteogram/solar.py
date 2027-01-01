"""Sun elevation and night periods (NOAA approximation, about a minute accurate)."""

from __future__ import annotations

import numpy as np
import pandas as pd

HORIZON_DEG = -0.833
"""Elevation of the sun's centre at sunrise/sunset: upper limb on the horizon, with refraction."""
STEP = pd.Timedelta(minutes=5)


def midnight_hour(longitude: float) -> int:
    """Full UTC hour nearest to mean solar midnight at ``longitude``: 0 from 7.5°W to 7.5°E."""
    return round(-longitude / 15) % 24


def solar_elevation(times: pd.DatetimeIndex, latitude: float, longitude: float) -> np.ndarray:
    """Degrees above the horizon at tz-aware ``times``."""
    utc = times.tz_convert("UTC")
    hours = (utc.hour + utc.minute / 60 + utc.second / 3600).to_numpy(dtype=float)
    gamma = 2 * np.pi / 365 * (utc.day_of_year.to_numpy() - 1 + (hours - 12) / 24)
    equation_of_time_min = 229.18 * (
        0.000075
        + 0.001868 * np.cos(gamma)
        - 0.032077 * np.sin(gamma)
        - 0.014615 * np.cos(2 * gamma)
        - 0.040849 * np.sin(2 * gamma)
    )
    declination = (
        0.006918
        - 0.399912 * np.cos(gamma)
        + 0.070257 * np.sin(gamma)
        - 0.006758 * np.cos(2 * gamma)
        + 0.000907 * np.sin(2 * gamma)
        - 0.002697 * np.cos(3 * gamma)
        + 0.00148 * np.sin(3 * gamma)
    )
    true_solar_min = hours * 60 + equation_of_time_min + 4 * longitude
    hour_angle = np.radians(true_solar_min / 4 - 180)
    lat = np.radians(latitude)
    cos_zenith = np.sin(lat) * np.sin(declination) + np.cos(lat) * np.cos(declination) * np.cos(
        hour_angle
    )
    return 90 - np.degrees(np.arccos(np.clip(cos_zenith, -1, 1)))


def night_intervals(
    start: pd.Timestamp,
    end: pd.Timestamp,
    latitude: float,
    longitude: float,
    step: pd.Timedelta = STEP,
) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Sunset-to-sunrise periods within [start, end], to ``step`` precision."""
    times = pd.date_range(start, end, freq=step)
    night = solar_elevation(times, latitude, longitude) < HORIZON_DEG
    padded = np.concatenate(([False], night, [False]))
    changes = np.flatnonzero(padded[1:] != padded[:-1])
    last = len(times) - 1
    return [
        (times[first], times[min(stop, last)])
        for first, stop in zip(changes[::2], changes[1::2], strict=True)
    ]
