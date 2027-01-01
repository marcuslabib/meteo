"""Render an interactive HTML meteogram with plotly."""

from __future__ import annotations

import html
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from meteogram.ensemble import Ensemble
from meteogram.favicon import INLINE_LINK
from meteogram.models import LICENCE_URLS, ModelStyle, assign_styles
from meteogram.panels import (
    DEFAULT_PANELS,
    DISCLAIMER,
    ECMWF_STATEMENT,
    HOUR,
    HOUR_STAMP,
    Dots,
    PanelData,
    RenderOptions,
    Spread,
    band_label,
    build_panel,
    consensus_label,
    footer,
    heading,
    legend_label,
    shows_ecmwf,
)
from meteogram.solar import night_intervals
from meteogram.theme import AXIS, BAND_ALPHAS, CONSENSUS, GRID, INK, INK_SECONDARY, NIGHT

FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif"
PANEL_PX = 210
TITLE_PX = 40
LEGEND_ROW_PX = 30
LEGEND_COLUMNS = 2
FOOTER_PX = 80
DOT_PX = 6
HOUR_MS = 3_600_000
CONSENSUS_GROUP = "all members"
HOVER_TIME = f"%a {HOUR_STAMP}"
HOVER_DATE = "%a %d.%m."
"""Heading over values that cover an hour: each of them names its hour itself."""
TICK_DATE = "\n%a %d.%m."
"""Second line of a tick label; plotly.js shows it where the date changes."""
LINKS = {
    "Open-Meteo.com": "https://open-meteo.com/",
    "Met Office": "https://www.metoffice.gov.uk/",
    "www.ecmwf.int": "https://www.ecmwf.int/",
    **LICENCE_URLS,
}


def credit_links(text: str) -> str:
    """Link the data provider and licence names, as CC BY asks for links next to the data."""
    for name, url in LINKS.items():
        text = text.replace(name, f'<a href="{url}">{name}</a>')
    return text


ECMWF_STATEMENT_HTML = credit_links(html.escape(ECMWF_STATEMENT))
DISCLAIMER_HTML = html.escape(DISCLAIMER)


def render_html(
    ensemble: Ensemble,
    path: Path,
    panel_keys: Sequence[str] = DEFAULT_PANELS,
    title: str = "Ensemble meteogram",
    now: datetime | None = None,
    options: RenderOptions | None = None,
    icon_links: str = INLINE_LINK,
) -> go.Figure:
    """Write a standalone HTML page; plotly.js is loaded from its CDN.

    ``icon_links`` are the ``<link>`` elements for the page's icon; by default the icon is
    part of the page.
    """
    options = options or RenderOptions()
    styles = assign_styles(ensemble.models)
    now = now or datetime.now(UTC)
    panels = [build_panel(key, ensemble, options) for key in panel_keys]
    nights = night_intervals(
        ensemble.time[0], ensemble.time[-1], ensemble.latitude, ensemble.longitude
    )

    heights = [panel.height for panel in panels]
    fig = make_subplots(
        rows=len(panels),
        cols=1,
        shared_xaxes=True,
        row_heights=heights,
        vertical_spacing=min(0.06, 0.25 / len(panels)),
        subplot_titles=[panel.title for panel in panels],
    )
    for annotation in fig.layout.annotations:
        annotation.update(x=0, xanchor="left", font={"size": 13, "color": INK})

    in_legend: set[str] = set()
    for row, panel in enumerate(panels, start=1):
        axis = "" if row == 1 else str(row)
        _add_consensus(fig, row, panel, ensemble, in_legend)
        for layer in panel.layers:
            _add_layer(fig, row, layer, panel, ensemble, styles[layer.model], in_legend)
        _scale_y(fig, row, panel)
        hover_time = HOVER_DATE if _has_mid_hour_values(panel) else HOVER_TIME
        fig.update_xaxes(row=row, col=1, hoverformat=hover_time)
        if panel.hover_title is not None:
            hover_title = panel.hover_title.format(time=f"%{{x|{HOVER_TIME}}}")
            fig.update_xaxes(row=row, col=1, unifiedhovertitle={"text": hover_title})
        for start, end in nights:
            fig.add_vrect(
                x0=_wall(start),
                x1=_wall(end),
                row=row,
                col=1,
                fillcolor=NIGHT,
                line_width=0,
                layer="below",
            )
        markers = [(panel.reference, INK_SECONDARY, "solid")]
        if ensemble.time[0] <= now <= ensemble.time[-1]:
            markers.append((pd.Timestamp(now), INK, "dot"))
        for when, color, dash in markers:
            if when is not None:
                fig.add_shape(
                    type="line",
                    x0=_wall(when),
                    x1=_wall(when),
                    y0=0,
                    y1=1,
                    xref=f"x{axis}",
                    yref=f"y{axis} domain",
                    line={"color": color, "width": 1, "dash": dash},
                )

    legend_rows = -(-len(in_legend) // LEGEND_COLUMNS)
    top = TITLE_PX + LEGEND_ROW_PX * legend_rows + 40
    height = top + FOOTER_PX + int(PANEL_PX * sum(heights))
    fig.update_layout(
        height=height,
        margin={"l": 60, "r": 20, "t": top, "b": FOOTER_PX},
        paper_bgcolor="white",
        plot_bgcolor="white",
        font={"family": FONT, "color": INK, "size": 12},
        title={
            "text": heading(title, now),
            "x": 0.01,
            "xanchor": "left",
            "y": 1 - 12 / height,
            "yanchor": "top",
            "font": {"size": 18},
        },
        legend={
            "orientation": "h",
            "x": 0,
            "xanchor": "left",
            "y": 1 - (TITLE_PX + 8) / height,
            "yanchor": "top",
            "yref": "container",
            # Fraction of the plot width; the symbol and padding come on top of it.
            "entrywidth": 0.9 / LEGEND_COLUMNS,
            "entrywidthmode": "fraction",
            "font": {"size": 12},
        },
        hovermode="x unified",
        hoverlabel={"font": {"family": FONT}},
    )
    fig.update_xaxes(
        showgrid=True,
        gridcolor=GRID,
        linecolor=AXIS,
        tickcolor=AXIS,
        tickformat=f"%HZ{TICK_DATE}",
        tickformatstops=[{"dtickrange": [None, HOUR_MS - 1], "value": f"%H:%MZ{TICK_DATE}"}],
        showspikes=True,
        spikemode="across",
        spikethickness=1,
        spikecolor=INK_SECONDARY,
        spikedash="solid",
    )
    fig.update_xaxes(range=[_wall(ensemble.time[0]), _wall(ensemble.time[-1])])
    fig.update_yaxes(gridcolor=GRID, linecolor=AXIS, zeroline=False)
    fig.add_annotation(
        text=credit_links(footer(ensemble)).replace("\n", "<br>"),
        xref="paper",
        yref="paper",
        x=0,
        y=0,
        yshift=-FOOTER_PX + 10,
        xanchor="left",
        yanchor="bottom",
        showarrow=False,
        font={"size": 11, "color": INK_SECONDARY},
    )

    chart = fig.to_html(
        full_html=False,
        include_plotlyjs="cdn",
        config={"displaylogo": False, "responsive": True},
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    page = _page(title, chart, page_notes(ensemble.models), icon_links)
    path.write_text(page, encoding="utf-8")
    return fig


def page_notes(models: Sequence[str]) -> str:
    """ECMWF's statement where ECMWF data is shown, then the disclaimer."""
    notes = [ECMWF_STATEMENT_HTML] if shows_ecmwf(models) else []
    return " ".join([*notes, DISCLAIMER_HTML])


def _page(title: str, chart: str, notes: str, icon_links: str) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
{icon_links}
<style>
  body {{ margin: 8px; font-family: {FONT}; }}
  .note {{ margin: 0 20px 1rem 60px; color: {INK_SECONDARY}; font-size: 11px; }}
</style>
</head>
<body>
{chart}
<p class="note">{notes}</p>
</body>
</html>
"""


def _wall(times: pd.DatetimeIndex | pd.Timestamp) -> pd.DatetimeIndex | pd.Timestamp:
    """UTC without its zone: plotly.js has no time zone support."""
    return times.tz_convert("UTC").tz_localize(None)


def _has_mid_hour_values(panel: PanelData) -> bool:
    return any(isinstance(layer, Dots) or layer.mid_hour for layer in panel.layers)


def _add_consensus(
    fig: go.Figure, row: int, panel: PanelData, ensemble: Ensemble, in_legend: set[str]
) -> None:
    if panel.consensus is None:
        return
    values = panel.consensus.dropna()
    hours = _hours(values.index)
    decimals = 0 if any(isinstance(layer, Dots) for layer in panel.layers) else 1
    fig.add_trace(
        go.Scatter(
            # An hvh step changes half-way between two points, which is where the hour of a
            # mid-hour value ends; the last hour needs a point at its end for its second half.
            x=_wall(values.index.insert(len(values), values.index[-1] + HOUR / 2)),
            y=[*values, values.iloc[-1]],
            text=[*hours, hours[-1]],
            mode="lines",
            line={"color": CONSENSUS, "width": 2, "shape": "hvh"},
            hovertemplate=(
                f"All members: %{{y:.{decimals}f}} {panel.unit} (%{{text}})<extra></extra>"
            ),
            name=consensus_label(ensemble),
            legendgroup=CONSENSUS_GROUP,
            legendrank=1001,
            showlegend=CONSENSUS_GROUP not in in_legend,
        ),
        row=row,
        col=1,
    )
    in_legend.add(CONSENSUS_GROUP)


def _add_layer(
    fig: go.Figure,
    row: int,
    layer: Spread | Dots,
    panel: PanelData,
    ensemble: Ensemble,
    style: ModelStyle,
    in_legend: set[str],
) -> None:
    common = {
        "legendgroup": layer.model,
        "name": legend_label(ensemble, layer.model, style),
        "showlegend": layer.model not in in_legend,
    }
    in_legend.add(layer.model)
    dots = {
        "mode": "markers",
        "marker": {"color": style.color, "size": DOT_PX, "symbol": style.symbol},
    }
    if isinstance(layer, Dots):
        values = layer.values.dropna()
        x = _wall(values.index)
        fig.add_trace(
            go.Scatter(
                x=x,
                y=values,
                text=_hours(values.index),
                hovertemplate=f"{style.label}: %{{y:.0f}} {panel.unit} (%{{text}})<extra></extra>",
                **_own_hour(x),
                **dots,
                **common,
            ),
            row=row,
            col=1,
        )
        return

    columns = {"median": layer.median}
    for i, band in enumerate(layer.bands):
        columns |= {f"low{i}": band.low, f"high{i}": band.high}
    frame = pd.DataFrame(columns).dropna()
    x = _wall(frame.index)
    common_band = {
        "legendgroup": layer.model,
        "showlegend": False,
        "hoverinfo": "skip",
        "mode": "lines",
        "line": {"width": 0},
    }
    for i, alpha in enumerate(BAND_ALPHAS):
        fig.add_trace(go.Scatter(x=x, y=frame[f"low{i}"], **common_band), row=row, col=1)
        fig.add_trace(
            go.Scatter(
                x=x,
                y=frame[f"high{i}"],
                fill="tonexty",
                fillcolor=_rgba(style.color, alpha),
                **common_band,
            ),
            row=row,
            col=1,
        )
    ranges = ", ".join(
        f"{band_label(band.levels)}: %{{customdata[{2 * i}]:.1f}}–%{{customdata[{2 * i + 1}]:.1f}}"
        for i, band in reversed(list(enumerate(layer.bands)))
    )
    if layer.mid_hour:
        median = {**dots, "text": _hours(frame.index)}
        ranges = f"%{{text}}; {ranges}"
    else:
        median = {"mode": "lines", "line": {"color": style.color, "width": 2, "dash": style.dash}}
    fig.add_trace(
        go.Scatter(
            x=x,
            y=frame["median"],
            customdata=frame.drop(columns="median").to_numpy(),
            hovertemplate=(
                f"{style.label}: <b>%{{y:.1f}}</b> {panel.unit} ({ranges})<extra></extra>"
            ),
            **_own_hour(x),
            **median,
            **common,
        ),
        row=row,
        col=1,
    )


def _own_hour(x: pd.DatetimeIndex) -> dict[str, object]:
    """Trace settings that list a point in the hover box only within half an hour of it.

    Without them plotly lists each trace's nearest point up to 20 px away, so a model whose
    data has ended stays in the box with its last value, for hours on a narrow screen.
    """
    if x.empty:
        return {}
    return {"xperiod": HOUR_MS, "xperiod0": x[0] - HOUR / 2, "xperiodalignment": "middle"}


def _hours(mid_hours: pd.DatetimeIndex) -> list[str]:
    """The hour around each time, as ``05–06Z``."""
    spans = zip(mid_hours - HOUR / 2, mid_hours + HOUR / 2, strict=True)
    return [f"{start:%H}–{end:%H}Z" for start, end in spans]


def _scale_y(fig: go.Figure, row: int, panel: PanelData) -> None:
    if panel.y_axis is not None:
        fig.update_yaxes(
            row=row, col=1, range=list(panel.y_axis.range), tickvals=list(panel.y_axis.ticks)
        )
    elif panel.y_top is not None:
        fig.update_yaxes(row=row, col=1, range=[-0.03 * panel.y_top, panel.y_top])
    elif panel.y_floor_zero:
        fig.update_yaxes(row=row, col=1, rangemode="tozero")


def _rgba(hex_color: str, alpha: float) -> str:
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{alpha})"
