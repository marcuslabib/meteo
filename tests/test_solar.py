import pandas as pd
import pytest

from meteogram.solar import HORIZON_DEG, midnight_hour, night_intervals, solar_elevation

REFERENCE = (50.93, 7.07)
TROMSO = (69.65, 18.96)


def local(text: str, tz: str = "Europe/Berlin") -> pd.Timestamp:
    return pd.Timestamp(text, tz=tz)


@pytest.mark.parametrize(
    ("longitude", "hour"),
    [(7.07, 0), (-7.4, 0), (8.0, 23), (77.2, 19), (-74.0, 5), (180.0, 12), (-180.0, 12)],
)
def test_midnight_hour_is_the_utc_hour_nearest_to_solar_midnight(longitude, hour):
    assert midnight_hour(longitude) == hour


def test_midnight_hour_lies_in_the_middle_of_the_night():
    midnight = pd.Timestamp("2026-12-10", tz="UTC") + pd.Timedelta(hours=midnight_hour(77.2))
    day = pd.Timedelta(hours=24)
    ((sunset, sunrise),) = night_intervals(midnight - day / 2, midnight + day / 2, 28.6, 77.2)
    assert abs((sunset + (sunrise - sunset) / 2) - midnight) <= pd.Timedelta(minutes=30)


@pytest.mark.parametrize("when", ["2026-12-11 08:24", "2026-12-11 16:25"])
def test_sun_is_at_the_horizon_at_open_meteos_sunrise_and_sunset(when):
    elevation = solar_elevation(pd.DatetimeIndex([local(when)]), *REFERENCE)[0]
    assert elevation == pytest.approx(HORIZON_DEG, abs=0.3)


def test_night_intervals_end_at_sunrise_and_start_at_sunset():
    nights = night_intervals(local("2026-12-11 00:00"), local("2026-12-11 23:59"), *REFERENCE)
    assert len(nights) == 2
    (first_start, sunrise), (sunset, last_end) = nights
    assert first_start == local("2026-12-11 00:00")
    assert abs(sunrise - local("2026-12-11 08:24")) <= pd.Timedelta(minutes=6)
    assert abs(sunset - local("2026-12-11 16:25")) <= pd.Timedelta(minutes=6)
    assert last_end == local("2026-12-11 23:55")


def test_polar_night_is_one_long_night_and_midnight_sun_has_none():
    start, end = local("2026-12-11 00:00", "Europe/Oslo"), local("2026-12-12 00:00", "Europe/Oslo")
    assert night_intervals(start, end, *TROMSO) == [(start, end)]
    start, end = local("2026-06-21 00:00", "Europe/Oslo"), local("2026-06-22 00:00", "Europe/Oslo")
    assert night_intervals(start, end, *TROMSO) == []
