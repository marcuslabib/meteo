from dataclasses import replace
from datetime import UTC, datetime
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

import matplotlib.dates as mdates
import numpy as np
import pandas as pd
import pytest
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from PIL import Image

from meteogram.favicon import FILE_LINKS, INLINE_LINK
from meteogram.models import assign_styles
from meteogram.panels import (
    BANDS,
    DISCLAIMER,
    ECMWF_STATEMENT,
    OKTA_AXIS,
    PRECIP_SCALE_HOURS,
    RenderOptions,
    build_panel,
)
from meteogram.plot import render, save_chart
from meteogram.solar import night_intervals
from meteogram.stats import accumulate, quantiles
from meteogram.theme import CONSENSUS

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
    assert "since 12.12. 12Z" in ax.get_title(loc="left")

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


def test_precipitation_probability_draws_dots_and_the_legend_shows_each_models_marker(
    sample, tmp_path
):
    fig = render(sample, tmp_path / "m.png", ["precipitation_probability"], now=BEFORE_SAMPLE)
    markers = [style.marker for style in assign_styles(sample.models).values()]
    _consensus, *dots = fig.axes[0].get_lines()
    assert [line.get_marker() for line in dots] == markers
    assert all(line.get_linestyle() == "None" for line in dots)
    assert [line.get_marker() for line in fig.legends[0].findobj(Line2D)] == [*markers, "None"]


def test_consensus_is_a_grey_step_over_each_hour_with_a_legend_entry(sample, tmp_path):
    fig = render(sample, tmp_path / "m.png", ["precipitation_probability"], now=BEFORE_SAMPLE)
    steps = fig.axes[0].get_lines()[0]
    assert steps.get_drawstyle() == "steps-post"
    assert steps.get_color() == CONSENSUS
    consensus = build_panel("precipitation_probability", sample, RenderOptions()).consensus
    hour_starts = pd.DatetimeIndex(steps.get_xdata()[:-1])
    assert list(hour_starts) == list(sample.time - pd.Timedelta(hours=1))
    np.testing.assert_allclose(np.asarray(steps.get_ydata(), dtype=float)[:-1], consensus)
    assert steps.get_xdata()[-1] == sample.time[-1]
    assert [text.get_text() for text in fig.legends[0].get_texts()][-1] == "All members (16)"


def test_wind_gusts_draw_the_median_as_dots_over_the_bands(sample, tmp_path):
    fig = render(sample, tmp_path / "m.png", ["wind_gusts"], now=BEFORE_SAMPLE)
    (gusts,) = fig.axes
    markers = [style.marker for style in assign_styles(sample.models).values()]
    _consensus, *medians = gusts.get_lines()
    assert [line.get_marker() for line in medians] == markers
    assert all(line.get_linestyle() == "None" for line in medians)
    assert len(gusts.collections) == len(BANDS) * len(sample.models)


def test_legend_has_no_markers_without_a_panel_of_dots(sample, tmp_path):
    fig = render(sample, tmp_path / "m.png", ["temperature"], now=BEFORE_SAMPLE)
    assert {line.get_marker() for line in fig.legends[0].findobj(Line2D)} == {"None"}


def _date_labels(fig: Figure) -> list[str]:
    return [label.get_text() for label in fig.axes[-1].get_xticklabels()]


def test_axis_and_heading_are_in_utc_and_say_so(sample, tmp_path):
    now = datetime(2026, 12, 11, 13, 59, tzinfo=ZoneInfo("Europe/Berlin"))
    fig = render(sample, tmp_path / "m.png", ["temperature"], title="Here", now=now)
    axis = fig.axes[0].xaxis
    noon = mdates.date2num(datetime(2026, 12, 11, 12, tzinfo=UTC))
    assert noon in axis.get_minorticklocs()
    assert axis.get_minor_formatter()(noon) == "12Z"
    midnight = mdates.date2num(datetime(2026, 12, 11, tzinfo=UTC))
    assert midnight in axis.get_majorticklocs()
    assert _date_labels(fig)[0] == "Fri 11.12."
    assert fig.texts[0].get_text() == "Here · generated 11.12.2026 12:59Z"


@pytest.mark.parametrize(
    ("first_hour", "dates"),
    [
        ("2026-12-11 00:00", ["Fri 11.12.", "Sat 12.12.", "Sun 13.12."]),
        ("2026-12-10 22:00", ["Fri 11.12.", "Sat 12.12.", "Sun 13.12."]),
        ("2026-12-10 19:00", ["Thu 10.12.", "Fri 11.12.", "Sat 12.12.", "Sun 13.12."]),
        ("2026-12-11 01:00", ["Fri 11.12.", "Sat 12.12.", "Sun 13.12.", ""]),
        ("2026-12-11 05:00", ["Fri 11.12.", "Sat 12.12.", "Sun 13.12.", ""]),
        ("2026-12-11 06:00", ["Fri 11.12.", "Sat 12.12.", "Sun 13.12.", "Mon 14.12."]),
    ],
)
def test_a_day_at_an_edge_of_the_chart_is_named_only_where_its_label_has_room(
    sample, tmp_path, first_hour, dates
):
    shift = pd.Timestamp(first_hour, tz="UTC") - sample.time[0]
    data = {key: table.set_axis(table.index + shift) for key, table in sample.data.items()}
    shifted = replace(sample, time=sample.time + shift, data=data)
    fig = render(shifted, tmp_path / "m.png", ["temperature"], now=BEFORE_SAMPLE)
    ticks = fig.axes[0].xaxis.get_majorticklocs()
    assert _date_labels(fig) == dates
    assert ticks[0] >= mdates.date2num(shifted.time[0])
    assert ticks[-1] <= mdates.date2num(shifted.time[-1])
    assert len(ticks) == len(dates)


def test_night_shading_follows_the_location(sample, tmp_path):
    here = render(sample, tmp_path / "h.png", ["temperature"], now=BEFORE_SAMPLE)
    polar = replace(sample, latitude=69.65, longitude=18.96)
    tromso = render(polar, tmp_path / "t.png", ["temperature"], now=BEFORE_SAMPLE)
    assert len(here.axes[0].patches) == 4
    assert len(tromso.axes[0].patches) == 1


def test_image_footer_gives_licence_texts_and_disclaimer(sample, tmp_path):
    fig = render(sample, tmp_path / "m.png", ["pressure"], now=BEFORE_SAMPLE)
    text = fig.get_supxlabel()
    assert "Licence texts: creativecommons.org/licenses/by/4.0" in text
    assert "by-sa" not in text
    assert " ".join(DISCLAIMER.split()) in " ".join(text.split())
    assert " ".join(ECMWF_STATEMENT.split()) in " ".join(text.split())


def _icon_links(svg_path):
    xhtml = "{http://www.w3.org/1999/xhtml}"
    first = ElementTree.parse(svg_path).getroot()[0]
    assert first.tag == xhtml + "head"
    return [(link.get("rel"), link.get("href")) for link in first.iter(xhtml + "link")]


def test_svg_chart_embeds_its_icon_in_a_head_below_the_root(sample, tmp_path):
    render(sample, tmp_path / "m.svg", ["pressure"], now=BEFORE_SAMPLE)
    [(rel, href)] = _icon_links(tmp_path / "m.svg")
    assert rel == "icon"
    assert href.startswith("data:image/svg+xml,") and f'href="{href}"' in INLINE_LINK


def test_svg_chart_links_the_icon_files_it_is_given(sample, tmp_path):
    fig = render(sample, tmp_path / "m.png", ["pressure"], now=BEFORE_SAMPLE)
    save_chart(fig, tmp_path / "m.svg", "Here", sample.models, icon_links=FILE_LINKS)
    assert _icon_links(tmp_path / "m.svg") == [
        ("icon", "favicon.ico"),
        ("icon", "favicon.svg"),
        ("apple-touch-icon", "apple-touch-icon.png"),
    ]
    assert b"favicon" not in (tmp_path / "m.png").read_bytes()


def test_image_files_carry_credit_licence_and_disclaimer_as_metadata(sample, tmp_path):
    for suffix in (".png", ".svg", ".pdf"):
        render(sample, tmp_path / f"m{suffix}", ["pressure"], title="Here", now=BEFORE_SAMPLE)
    png = Image.open(tmp_path / "m.png").text
    assert png["Title"] == "Here"
    assert png["Copyright"].startswith("Weather data by Open-Meteo.com (CC BY 4.0)")
    assert png["Copyright"].endswith("Licence texts: creativecommons.org/licenses/by/4.0")
    assert "Source: www.ecmwf.int" in png["Copyright"]
    assert png["Disclaimer"] == DISCLAIMER
    svg = (tmp_path / "m.svg").read_text()
    assert "<dc:rights>" in svg and "chart licensed CC BY 4.0" in svg
    assert "<dc:title>Here</dc:title>" in svg
    assert b"/Subject" in (tmp_path / "m.pdf").read_bytes()
