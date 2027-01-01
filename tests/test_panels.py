import re
from dataclasses import replace
from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest

from meteogram.models import assign_styles
from meteogram.panels import (
    DEFAULT_PANELS,
    ECMWF_STATEMENT,
    MINUTE_STAMP,
    OKTA_AXIS,
    PANELS,
    PERCENT_AXIS,
    Dots,
    RenderOptions,
    Spread,
    attribution,
    build_panel,
    consensus_label,
    footer,
    legend_label,
    licence_texts,
    parse_time,
    resolve_precip_from,
    stamp,
)
from meteogram.stats import exceedance_probability


@pytest.mark.parametrize("key", list(PANELS))
def test_every_panel_has_one_layer_per_model_and_a_resolved_title(sample, key):
    panel = build_panel(key, sample, RenderOptions())
    assert [layer.model for layer in panel.layers] == sample.models
    assert "{" not in panel.title


def test_cloud_cover_is_an_ensemble_spread_in_oktas(sample):
    panel = build_panel("cloud_cover", sample, RenderOptions())
    assert all(isinstance(layer, Spread) for layer in panel.layers)
    assert panel.title == "Cloud cover (okta)"
    assert panel.y_axis == OKTA_AXIS
    for layer in panel.layers:
        percent = sample.members("cloud_cover", layer.model).median(axis=1)
        pd.testing.assert_series_equal(layer.median, percent / 12.5, check_names=False)
        outer, inner = layer.bands
        frame = pd.concat(
            [outer.low, inner.low, layer.median, inner.high, outer.high], axis=1
        ).dropna()
        assert frame.stack().between(0, 8).all()
        assert frame.diff(axis=1).iloc[:, 1:].ge(0).all().all()


PROBABILITY_LIMITS_MM = {"precipitation_probability": 0.1, "precipitation_probability_05mm": 0.5}


@pytest.mark.parametrize(("key", "limit"), PROBABILITY_LIMITS_MM.items())
def test_precipitation_probability_is_a_dot_per_hour_at_mid_hour_in_percent(sample, key, limit):
    panel = build_panel(key, sample, RenderOptions())
    assert panel.title == f"Probability of precipitation ≥ {limit} mm/h (%)"
    assert all(isinstance(layer, Dots) for layer in panel.layers)
    assert panel.unit == "%"
    assert panel.y_axis == PERCENT_AXIS
    for layer in panel.layers:
        hour_ending_at_stamp = exceedance_probability(
            sample.members("precipitation", layer.model), limit
        )
        assert list(layer.values.index) == list(sample.time - pd.Timedelta(minutes=30))
        np.testing.assert_array_equal(layer.values, hour_ending_at_stamp * 100)


def test_the_higher_precipitation_limit_is_shown_directly_below_and_is_never_more_likely(sample):
    lower, higher = PROBABILITY_LIMITS_MM
    assert DEFAULT_PANELS.index(higher) == DEFAULT_PANELS.index(lower) + 1
    low, high = (build_panel(key, sample, RenderOptions()) for key in (lower, higher))
    assert (high.consensus.dropna() <= low.consensus.dropna()).all()
    assert (high.consensus < low.consensus).any()
    for low_dots, high_dots in zip(low.layers, high.layers, strict=True):
        assert (high_dots.values.dropna() <= low_dots.values.dropna()).all()


def test_wind_gusts_are_a_spread_at_mid_hour_and_no_other_spread_is(sample):
    for key in PANELS:
        panel = build_panel(key, sample, RenderOptions())
        spreads = [layer for layer in panel.layers if isinstance(layer, Spread)]
        assert {layer.mid_hour for layer in spreads} <= {key == "wind_gusts"}
    for layer in build_panel("wind_gusts", sample, RenderOptions()).layers:
        mid_hours = list(sample.time - pd.Timedelta(minutes=30))
        assert list(layer.median.index) == mid_hours
        assert all(
            list(band.low.index) == list(band.high.index) == mid_hours for band in layer.bands
        )
        hourly_maximum = sample.members("wind_gusts_10m", layer.model).median(axis=1)
        np.testing.assert_allclose(layer.median, hourly_maximum)


def test_consensus_is_the_statistic_over_all_members_of_all_models_at_mid_hour(sample):
    mid_hours = list(sample.time - pd.Timedelta(minutes=30))
    rain = sample.data["precipitation"]
    for key, limit in PROBABILITY_LIMITS_MM.items():
        probability = build_panel(key, sample, RenderOptions()).consensus
        assert list(probability.index) == mid_hours
        np.testing.assert_allclose(
            probability, (rain >= limit).sum(axis=1) / rain.notna().sum(axis=1) * 100
        )
    gusts = build_panel("wind_gusts", sample, RenderOptions()).consensus
    assert list(gusts.index) == mid_hours
    np.testing.assert_allclose(gusts, sample.data["wind_gusts_10m"].median(axis=1))
    assert consensus_label(sample) == "All members (16)"


def test_consensus_only_for_probability_and_gusts_and_only_with_several_models(sample):
    with_consensus = {*PROBABILITY_LIMITS_MM, "wind_gusts"}
    for key in PANELS:
        consensus = build_panel(key, sample, RenderOptions()).consensus
        assert (consensus is not None) == (key in with_consensus)
    one_model = {variable: frame[["ncep_gefs_seamless"]] for variable, frame in sample.data.items()}
    alone = replace(sample, data=one_model)
    assert alone.models == ["ncep_gefs_seamless"]
    for key in with_consensus:
        assert build_panel(key, alone, RenderOptions()).consensus is None
    assert "grey steps" not in footer(alone)


def test_only_accumulation_panels_head_the_values_of_a_time_step_with_accumulated_until(sample):
    for key in PANELS:
        expected = "Accumulated until {time}" if "accumulated" in key else None
        assert build_panel(key, sample, RenderOptions()).hover_title == expected


def test_precip_from_only_affects_accumulation_panels(sample):
    options = RenderOptions(precip_from=sample.time[30])
    accumulated = build_panel("snowfall_accumulated", sample, options)
    assert accumulated.reference == sample.time[30]
    assert accumulated.y_top is not None
    assert accumulated.title == "Accumulated snowfall since 12.12. 05Z (cm)"
    gusts = build_panel("wind_gusts", sample, options)
    assert gusts.reference is None
    assert gusts.y_top is None
    assert all(isinstance(layer, Spread) for layer in gusts.layers)


def test_legend_label_shows_members_and_run_time(sample):
    styles = assign_styles(sample.models)
    label = legend_label(sample, "dwd_icon_d2_eps", styles["dwd_icon_d2_eps"])
    assert re.fullmatch(r"DWD ICON-D2-EPS \(4\) · run \d\d\.\d\d\. \d\dZ", label)
    gefs = legend_label(sample, "ncep_gefs_seamless", styles["ncep_gefs_seamless"])
    assert gefs == "NCEP GEFS seamless (4)"
    sample.runs.clear()
    assert legend_label(sample, "dwd_icon_d2_eps", styles["dwd_icon_d2_eps"]) == (
        "DWD ICON-D2-EPS (4)"
    )


def test_attribution_adds_ecmwf_statement_only_when_ecmwf_data_is_shown():
    with_ecmwf = attribution(["ecmwf_ifs_europe_ensemble", "gfs_seamless"])
    assert with_ecmwf[1] == ECMWF_STATEMENT
    assert "Source: www.ecmwf.int" in ECMWF_STATEMENT
    assert ECMWF_STATEMENT not in attribution(["gfs_seamless", "ukmo_global_ensemble_20km"])


def test_licence_texts_add_share_alike_only_for_met_office_data():
    by = "creativecommons.org/licenses/by/4.0"
    assert licence_texts(["gfs_seamless"]) == f"Licence texts: {by}"
    assert licence_texts(["gfs_seamless", "ukmo_global_ensemble_20km"]) == (
        f"Licence texts: {by} · creativecommons.org/licenses/by-sa/4.0"
    )


def test_footer_credits_open_meteo_and_the_upstream_providers_of_the_shown_models(sample):
    legend, credit = footer(sample).split("\n")
    assert "grid point" in legend
    assert legend.endswith("times in UTC (Z)")
    assert "dots: values for the hour around them" in legend
    assert "grey steps: all members of all models together" in legend
    assert credit.startswith("Weather data by Open-Meteo.com (CC BY 4.0), based on data from")
    assert "based on data from Deutscher Wetterdienst, ECMWF, NOAA NCEP;" in credit
    assert "Met Office" not in credit
    assert credit.endswith("chart licensed CC BY 4.0")


def test_stamps_are_utc_with_a_z_and_minutes_only_where_asked_for():
    in_berlin = pd.Timestamp("2026-12-12 13:05", tz="Europe/Berlin")
    assert stamp(in_berlin) == "12.12. 12Z"
    assert stamp(in_berlin, MINUTE_STAMP) == "12.12.2026 12:05Z"
    assert stamp(datetime(2026, 12, 12, 12, tzinfo=UTC)) == "12.12. 12Z"


def test_parse_time_reads_times_without_offset_as_utc():
    expected = pd.Timestamp("2026-12-12 12:00", tz="UTC")
    for value in (
        "2026-12-12T12:00Z",
        "2026-12-12 12:00",
        "2026-12-12T13:00+01:00",
        datetime(2026, 12, 12, 12, tzinfo=UTC),
        datetime(2026, 12, 12, 12),
    ):
        when = parse_time(value)
        assert when == expected
        assert str(when.tz) == "UTC"
    during_an_hour = pd.Timestamp("2026-12-12 13:40:31.123456", tz="Europe/Berlin")
    assert parse_time("now", during_an_hour) == expected
    assert str(parse_time("now").tz) == "UTC"


def test_parse_time_reads_the_other_iso_forms():
    assert parse_time(" 2026-12-12T12Z ") == pd.Timestamp("2026-12-12 12:00", tz="UTC")
    assert parse_time("20261212T1200") == pd.Timestamp("2026-12-12 12:00", tz="UTC")
    assert parse_time("2026-12-12") == pd.Timestamp("2026-12-12 00:00", tz="UTC")


@pytest.mark.parametrize(
    "value",
    [
        "garbage",
        "",
        "02.01.2027 09:00",
        "13.01.2027 09:00",
        "01/02/2027 09:00",
        "2 Jan 2027 09:00",
        "2027-1-2 9:00",
        "02.01. 09Z",
        "2027-02-30T09:00",
    ],
)
def test_parse_time_rejects_what_is_not_an_iso_date_and_time(value):
    with pytest.raises(ValueError, match="ISO form"):
        parse_time(value)


def test_precip_reference_is_a_time_step_and_is_ignored_outside_the_forecast(sample):
    assert resolve_precip_from(None, sample) is None
    assert resolve_precip_from("2026-12-12T12:00Z", sample) == sample.time[37]
    assert resolve_precip_from("2026-12-12 12:00", sample) == sample.time[37]
    assert resolve_precip_from("2026-12-12T13:00+01:00", sample) == sample.time[37]
    assert resolve_precip_from("2026-12-01 12:00", sample) is None
    assert resolve_precip_from("2026-12-20 12:00", sample) is None


@pytest.mark.parametrize(
    "value",
    [
        "2026-12-12T12:30Z",
        "2026-12-12 13:00:01",
        "2026-12-12T18:00+05:30",
        "2026-12-01 12:30",
        "2026-12-20 12:30",
    ],
)
def test_precip_reference_within_a_utc_hour_is_an_error_also_outside_the_forecast(sample, value):
    with pytest.raises(ValueError, match="not a full hour in UTC"):
        resolve_precip_from(value, sample)


def test_precip_reference_now_is_the_start_of_the_current_hour(sample):
    during_an_hour = pd.Timestamp("2026-12-12 13:40:31.123456", tz="Europe/Berlin")
    assert resolve_precip_from("now", sample, during_an_hour) == sample.time[37]
    assert resolve_precip_from(" NOW ", sample, during_an_hour) == sample.time[37]


def test_precip_reference_now_reads_the_clock(sample):
    current_hour = pd.Timestamp.now(tz="UTC").floor("h")
    time = (sample.time - sample.time[37] + current_hour).as_unit(sample.time.unit)
    step = resolve_precip_from("now", replace(sample, time=time))
    assert current_hour <= step <= pd.Timestamp.now(tz="UTC")


def test_accumulation_is_zero_at_the_reference_and_the_next_hours_precipitation_after_it(sample):
    start, next_hour = sample.time[37], sample.time[38]
    panel = build_panel("precipitation_accumulated", sample, RenderOptions(precip_from=start))
    for layer in panel.layers:
        members = sample.members("precipitation", layer.model)
        assert layer.median.loc[: sample.time[36]].isna().all()
        assert layer.median.loc[start] == 0.0
        assert layer.median.loc[next_hour] == pytest.approx(members.loc[next_hour].median())
