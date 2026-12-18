from dataclasses import replace
from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest

from meteogram.panels import BANDS, OKTA_AXIS, PRECIP_SCALE_HOURS, RenderOptions
from meteogram.plot import render
from meteogram.solar import night_intervals
from meteogram.stats import accumulate, quantiles

BEFORE_SAMPLE = datetime(2026, 12, 1, tzinfo=UTC)


def test_accumulated_precipitation_starts_at_reference_and_fills_axis_after_12_hours(
    sample, tmp_path
):
    start = sample.time[37]
    fig = render(
        sample,
        tmp_path / "m.png",
        ["precipitation_accumulated"],
        now=BEFORE_SAMPLE,
        options=RenderOptions(precip_from=start),
    )
    ax = fig.axes[0]
    assert "since Sat 12.12. 13:00" in ax.get_title(loc="left")

    end = start + pd.Timedelta(hours=PRECIP_SCALE_HOURS)
    top = BANDS[0][1]
    upper = pd.concat(
        quantiles(accumulate(sample.members("precipitation", model), start), [top]).loc[
            start:end, top
        ]
        for model in sample.models_for("precipitation")
    )
    assert ax.get_ylim()[1] == pytest.approx(upper.max())

    medians = [line for line in ax.get_lines() if len(line.get_ydata()) == len(sample.time)]
    assert len(medians) == len(sample.models_for("precipitation"))
    for line in medians:
        y = np.asarray(line.get_ydata(), dtype=float)
        assert np.isnan(y[:37]).all()
        assert y[37] == 0.0


def test_accumulated_precipitation_without_reference_starts_with_the_data(sample, tmp_path):
    fig = render(sample, tmp_path / "m.png", ["precipitation_accumulated"], now=BEFORE_SAMPLE)
    ax = fig.axes[0]
    assert ax.get_title(loc="left") == "Accumulated precipitation (mm)"
    for line in ax.get_lines():
        assert not np.isnan(np.asarray(line.get_ydata(), dtype=float)[1:]).all()


def test_cloud_cover_draws_a_median_per_model_on_an_okta_axis(sample, tmp_path):
    fig = render(sample, tmp_path / "m.png", ["cloud_cover"], now=BEFORE_SAMPLE)
    (clouds,) = fig.axes
    nights = night_intervals(sample.time[0], sample.time[-1], sample.latitude, sample.longitude)
    assert len(clouds.get_lines()) == len(sample.models_for("cloud_cover"))
    assert len(clouds.collections) == len(BANDS) * len(sample.models_for("cloud_cover"))
    assert len(clouds.patches) == len(nights)
    assert clouds.get_ylim() == OKTA_AXIS.range
    assert list(clouds.get_yticks()) == list(OKTA_AXIS.ticks)


def test_night_shading_follows_the_location(sample, tmp_path):
    here = render(sample, tmp_path / "h.png", ["temperature"], now=BEFORE_SAMPLE)
    polar = replace(sample, latitude=69.65, longitude=18.96)
    tromso = render(polar, tmp_path / "t.png", ["temperature"], now=BEFORE_SAMPLE)
    assert len(here.axes[0].patches) == 4
    assert len(tromso.axes[0].patches) == 1
