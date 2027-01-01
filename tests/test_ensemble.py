import math

import pandas as pd
import pytest

from meteogram.ensemble import parse

T0 = 1796943600  # 2026-12-11 00:00 Europe/Berlin


def payload(hourly: dict, timezone: str = "Europe/Berlin", units: dict | None = None) -> dict:
    return {
        "latitude": 50.9,
        "longitude": 6.9,
        "elevation": 60.0,
        "timezone": timezone,
        "hourly_units": units or {},
        "hourly": hourly,
    }


def test_sample_has_all_models_and_members(sample):
    assert sample.models == [
        "dwd_icon_d2_eps_native",
        "dwd_icon_d2_eps",
        "ecmwf_ifs_europe_ensemble",
        "ncep_gefs_seamless",
    ]
    assert set(sample.data) == {
        "temperature_2m",
        "precipitation",
        "cloud_cover",
        "wind_speed_10m",
        "wind_gusts_10m",
        "snowfall",
        "pressure_msl",
    }
    for model in sample.models:
        assert list(sample.members("temperature_2m", model).columns) == [0, 1, 2, 3]
    assert sample.units["temperature_2m"] == "°C"
    assert sample.time[0] == pd.Timestamp("2026-12-10 23:00", tz="UTC")


def test_missing_values_beyond_model_horizon_become_nan(sample):
    icon = sample.members("temperature_2m", "dwd_icon_d2_eps")
    assert icon.iloc[0].notna().all()
    assert icon.iloc[-1].isna().all()
    assert sample.member_count("dwd_icon_d2_eps") == 4


def test_control_run_is_member_zero_and_model_suffix_is_parsed():
    ens = parse(
        payload(
            {
                "time": [T0, T0 + 3600],
                "temperature_2m_ecmwf_ifs025_ensemble": [1.0, 2.0],
                "temperature_2m_member01_ecmwf_ifs025_ensemble": [3.0, None],
                "temperature_2m_ncep_gefs_seamless": [5.0, 6.0],
            }
        ),
        ["temperature_2m"],
        ["ecmwf_ifs025_ensemble", "gfs_seamless"],
    )
    assert ens.models == ["ecmwf_ifs025_ensemble", "ncep_gefs_seamless"]
    ecmwf = ens.members("temperature_2m", "ecmwf_ifs025_ensemble")
    assert ecmwf[0].tolist() == [1.0, 2.0]
    assert ecmwf[1].iloc[0] == 3.0
    assert math.isnan(ecmwf[1].iloc[1])


def test_single_model_keys_have_no_suffix():
    ens = parse(
        payload({"time": [T0], "precipitation": [0.0], "precipitation_member07": [1.5]}),
        ["precipitation"],
        ["ecmwf_ifs025_ensemble"],
    )
    members = ens.members("precipitation", "ecmwf_ifs025_ensemble")
    assert members.columns.tolist() == [0, 7]


def test_unsuffixed_keys_with_several_models_are_rejected():
    with pytest.raises(ValueError, match="no model suffix"):
        parse(payload({"time": [T0], "precipitation": [0.0]}), ["precipitation"], ["a", "b"])


def test_variable_names_sharing_a_prefix_are_kept_apart():
    ens = parse(
        payload(
            {
                "time": [T0],
                "cloud_cover_ukmo_x": [10.0],
                "cloud_cover_low_ukmo_x": [20.0],
                "cloud_cover_low_member01_ukmo_x": [30.0],
            }
        ),
        ["cloud_cover", "cloud_cover_low"],
        ["ukmo_x", "other"],
    )
    assert ens.members("cloud_cover", "ukmo_x").columns.tolist() == [0]
    assert ens.members("cloud_cover_low", "ukmo_x").iloc[0].tolist() == [20.0, 30.0]


def test_times_stay_utc_whatever_zone_the_response_names():
    t = int(pd.Timestamp("2026-03-29 00:00", tz="UTC").timestamp())
    ens = parse(payload({"time": [t, t + 3600], "x": [0.0, 0.0]}), ["x"], ["m"])
    assert str(ens.time.tz) == "UTC"
    assert [ts.hour for ts in ens.time] == [0, 1]


def test_steps_within_utc_hours_are_rejected():
    half_hour_zone = {"time": [T0 + 1800, T0 + 5400], "x": [0.0, 0.0]}
    with pytest.raises(ValueError, match="timezone=GMT"):
        parse(payload(half_hour_zone, timezone="Asia/Kolkata"), ["x"], ["m"])


def test_iso_times_are_rejected():
    with pytest.raises(ValueError, match="unixtime"):
        parse(payload({"time": ["2026-12-11T00:00"], "x": [0.0]}), ["x"], ["m"])


def test_unrequested_variable_is_rejected():
    with pytest.raises(ValueError, match="matches none"):
        parse(payload({"time": [T0], "rain_m": [0.0]}), ["precipitation"], ["m"])


def test_step_at_or_before_snaps_down_to_the_full_hour(sample):
    step = sample.time[10]
    assert sample.step_at_or_before(step) == step
    assert sample.step_at_or_before(step + pd.Timedelta(minutes=59)) == step
    assert sample.step_at_or_before(step + pd.Timedelta("59min 59.999999s")) == step


def test_step_at_or_before_rejects_times_outside_the_data(sample):
    with pytest.raises(ValueError, match=r"2026-12-13 23:00Z is outside the forecast \(2026-12-10"):
        sample.step_at_or_before(sample.time[-1] + pd.Timedelta(hours=1))
