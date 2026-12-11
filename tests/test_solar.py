import pandas as pd
import pytest

from meteogram.solar import HORIZON_DEG, night_intervals, solar_elevation

REFERENCE = (50.93, 7.07)
TROMSO = (69.65, 18.96)


def local(text: str, tz: str = "Europe/Berlin") -> pd.Timestamp:
    return pd.Timestamp(text, tz=tz)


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
