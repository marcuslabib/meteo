from datetime import UTC, datetime

import pandas as pd

from meteogram.favicon import FILE_LINKS, INLINE_LINK
from meteogram.html import (
    DISCLAIMER_HTML,
    ECMWF_STATEMENT_HTML,
    credit_links,
    page_notes,
    render_html,
)
from meteogram.panels import BANDS, DEFAULT_PANELS, OKTA_AXIS, RenderOptions
from meteogram.theme import CONSENSUS

BEFORE_SAMPLE = datetime(2026, 12, 1, tzinfo=UTC)


def test_writes_page_with_a_legend_entry_per_model_and_one_for_all_members(sample, tmp_path):
    path = tmp_path / "m.html"
    fig = render_html(sample, path, now=BEFORE_SAMPLE)
    html = path.read_text()
    assert "cdn.plot.ly" in html
    assert "Open-Meteo.com" in html
    legend = [trace.name for trace in fig.data if trace.showlegend]
    assert len(legend) == len(sample.models) + 1
    assert legend.count("All members (16)") == 1
    assert len(fig.layout.annotations) >= len(DEFAULT_PANELS)


def test_cloud_cover_is_bands_and_median_per_model_on_an_okta_axis(sample, tmp_path):
    fig = render_html(sample, tmp_path / "m.html", ["cloud_cover"], now=BEFORE_SAMPLE)
    assert len(fig.data) == (2 * len(BANDS) + 1) * len(sample.models_for("cloud_cover"))
    (median, *_) = [trace for trace in fig.data if trace.showlegend]
    assert "10%–90%: %{customdata[2]:.1f}–%{customdata[3]:.1f}" in median.hovertemplate
    assert "5%–95%: %{customdata[0]:.1f}–%{customdata[1]:.1f}" in median.hovertemplate
    assert [trace.type for trace in fig.data] == ["scatter"] * len(fig.data)
    assert tuple(fig.layout.yaxis.range) == OKTA_AXIS.range
    assert tuple(fig.layout.yaxis.tickvals) == OKTA_AXIS.ticks
    assert [shape for shape in fig.layout.shapes if shape.type == "rect"]


def test_precipitation_probability_is_dots_at_mid_hour_that_name_their_hour(sample, tmp_path):
    fig = render_html(sample, tmp_path / "m.html", ["precipitation_probability"], now=BEFORE_SAMPLE)
    _consensus, *dots = fig.data
    assert [trace.mode for trace in dots] == ["markers"] * len(sample.models)
    first = dots[0]
    assert str(first.x[1]).replace("T", " ").startswith("2026-12-11 00:30")
    assert first.text[1] == "00:00–01:00"
    assert "(%{text})" in first.hovertemplate
    assert {trace.marker.symbol for trace in dots} == {"circle", "square"}


def test_consensus_is_a_grey_step_that_changes_between_the_mid_hours(sample, tmp_path):
    fig = render_html(
        sample, tmp_path / "m.html", ["precipitation_probability", "wind_gusts"], now=BEFORE_SAMPLE
    )
    probability, gusts = [trace for trace in fig.data if trace.legendgroup == "all members"]
    assert (probability.showlegend, gusts.showlegend) == (True, False)
    assert probability.line.shape == "hvh"
    assert probability.line.color == CONSENSUS
    assert str(probability.x[1]).replace("T", " ").startswith("2026-12-11 00:30")
    assert str(probability.x[-1]).replace("T", " ").startswith("2026-12-13 23:00")
    assert probability.y[-1] == probability.y[-2]
    assert probability.text[1] == "00:00–01:00"
    assert "All members: %{y:.0f} %" in probability.hovertemplate
    assert "All members: %{y:.1f} km/h" in gusts.hovertemplate


def test_wind_gusts_are_median_dots_at_mid_hour_that_name_their_hour(sample, tmp_path):
    fig = render_html(sample, tmp_path / "m.html", ["wind_gusts"], now=BEFORE_SAMPLE)
    medians = [trace for trace in fig.data if trace.mode == "markers"]
    assert len(medians) == len(sample.models)
    bands = [trace for trace in fig.data if not trace.showlegend]
    first, band = medians[0], bands[0]
    assert str(first.x[1]).replace("T", " ").startswith("2026-12-11 00:30")
    assert list(band.x) == list(first.x)
    assert first.text[1] == "00:00–01:00"
    assert "(%{text}; 10%–90%: " in first.hovertemplate


def test_other_spreads_stay_lines_at_their_time_stamp(sample, tmp_path):
    fig = render_html(sample, tmp_path / "m.html", ["wind_speed"], now=BEFORE_SAMPLE)
    medians = [trace for trace in fig.data if trace.showlegend]
    assert [trace.mode for trace in medians] == ["lines"] * len(sample.models)
    assert "%{text}" not in medians[0].hovertemplate
    assert str(medians[0].x[1]).replace("T", " ").startswith("2026-12-11 01:00")


def test_hover_lists_a_value_only_within_half_an_hour_of_it(sample, tmp_path):
    fig = render_html(
        sample, tmp_path / "m.html", ["temperature", "precipitation_probability"], now=BEFORE_SAMPLE
    )
    hovered = [trace for trace in fig.data if trace.showlegend or trace.mode == "markers"]
    models = [trace for trace in hovered if trace.legendgroup != "all members"]
    assert len(models) == 2 * len(sample.models)
    for trace in models:
        assert trace.xperiod == 3_600_000
        assert trace.xperiodalignment == "middle"
        assert trace.xperiod0 == pd.Timestamp(trace.x[0]) - pd.Timedelta(minutes=30)
    ends = {trace.legendgroup: pd.Timestamp(trace.x[-1]) for trace in models[:4]}
    assert ends["dwd_icon_d2_eps_native"] < ends["ecmwf_ifs_europe_ensemble"]


def test_a_model_without_values_gets_no_hover_period(sample, tmp_path):
    sample.data["wind_gusts_10m"].loc[:, "ncep_gefs_seamless"] = float("nan")
    fig = render_html(sample, tmp_path / "m.html", ["wind_gusts"], now=BEFORE_SAMPLE)
    (empty,) = [
        trace
        for trace in fig.data
        if trace.legendgroup == "ncep_gefs_seamless" and trace.mode == "markers"
    ]
    assert len(empty.x) == 0
    assert empty.xperiod is None


def test_accumulation_panels_head_the_hover_with_accumulated_until(sample, tmp_path):
    fig = render_html(
        sample, tmp_path / "m.html", ["temperature", "snowfall_accumulated"], now=BEFORE_SAMPLE
    )
    assert fig.layout.xaxis.unifiedhovertitle.text is None
    assert fig.layout.xaxis2.unifiedhovertitle.text == "Accumulated until %{x|%a %d.%m. %H:%M}"


def test_line_panels_get_night_shading_and_the_reference_marker(sample, tmp_path):
    options = RenderOptions(precip_from=sample.time[30])
    fig = render_html(
        sample,
        tmp_path / "m.html",
        ["precipitation_accumulated"],
        now=BEFORE_SAMPLE,
        options=options,
    )
    assert [shape for shape in fig.layout.shapes if shape.type == "rect"]
    lines = [shape for shape in fig.layout.shapes if shape.type == "line"]
    assert len(lines) == 1
    assert "since" in fig.layout.annotations[0].text


def test_times_are_local_wall_clock(sample, tmp_path):
    fig = render_html(sample, tmp_path / "m.html", ["temperature"], now=BEFORE_SAMPLE)
    first = fig.data[0].x[0]
    assert str(first).startswith("2026-12-11T00:00") or str(first).startswith("2026-12-11 00:00")


def test_page_has_title_ecmwf_statement_and_disclaimer(sample, tmp_path):
    path = tmp_path / "m.html"
    render_html(sample, path, ["temperature"], title="A < B", now=BEFORE_SAMPLE)
    page = path.read_text()
    assert "<title>A &lt; B</title>" in page
    assert ECMWF_STATEMENT_HTML in page
    assert DISCLAIMER_HTML in page


def test_page_embeds_its_icon_unless_given_links_to_icon_files(sample, tmp_path):
    path = tmp_path / "m.html"
    render_html(sample, path, ["temperature"], now=BEFORE_SAMPLE)
    assert INLINE_LINK in path.read_text()
    render_html(sample, path, ["temperature"], now=BEFORE_SAMPLE, icon_links=FILE_LINKS)
    page = path.read_text()
    assert FILE_LINKS in page
    assert INLINE_LINK not in page


def test_ecmwf_statement_only_when_ecmwf_data_is_shown():
    assert ECMWF_STATEMENT_HTML in page_notes(["ecmwf_aifs025_ensemble", "gfs_seamless"])
    assert page_notes(["gfs_seamless"]) == DISCLAIMER_HTML


def test_ecmwf_statement_links_its_source_and_licence():
    assert 'Source: <a href="https://www.ecmwf.int/">www.ecmwf.int</a>' in ECMWF_STATEMENT_HTML
    cc_by = '(<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>) licence'
    assert cc_by in ECMWF_STATEMENT_HTML


def test_credit_links_the_met_office_and_its_licence():
    text = credit_links("based on data from Met Office (© Crown copyright, CC BY-SA 4.0)")
    assert '<a href="https://www.metoffice.gov.uk/">Met Office</a>' in text
    assert '<a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>' in text


def test_footer_links_provider_and_licences(sample, tmp_path):
    fig = render_html(sample, tmp_path / "m.html", ["temperature"], now=BEFORE_SAMPLE)
    footer = fig.layout.annotations[-1].text
    assert '<a href="https://open-meteo.com/">Open-Meteo.com</a>' in footer
    assert "https://creativecommons.org/licenses/by/4.0/" in footer
    assert "by-sa" not in footer
    assert "<br>" in footer
