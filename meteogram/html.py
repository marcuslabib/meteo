"""Render an interactive HTML meteogram with plotly."""

from __future__ import annotations

import html
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from meteogram.ensemble import Ensemble
from meteogram.models import LICENCE_URLS, ModelStyle, assign_styles, data_sources
from meteogram.panels import (
    DEFAULT_PANELS,
    DISCLAIMER,
    Curve,
    PanelData,
    RenderOptions,
    Spread,
    band_label,
    build_panel,
    footer,
    heading,
    legend_label,
)
from meteogram.solar import night_intervals
from meteogram.theme import AXIS, BAND_ALPHAS, GRID, INK, INK_SECONDARY, NIGHT

FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif"
PANEL_PX = 210
TITLE_PX = 40
LEGEND_ROW_PX = 30
LEGEND_COLUMNS = 2
FOOTER_PX = 80
LINKS = {
    "Open-Meteo.com": "https://open-meteo.com/",
    "Met Office": "https://www.metoffice.gov.uk/",
    **LICENCE_URLS,
}

# The wording ECMWF's terms (apps.ecmwf.int/datasets/licences/general/) require on services
# built with its data: statement, source, licence statement and disclaimer.
ECMWF_STATEMENT = (
    "This service is based on data and products of the European Centre for Medium-Range "
    'Weather Forecasts (ECMWF). Source: <a href="https://www.ecmwf.int/">www.ecmwf.int</a>. '
    "This ECMWF data is published under a Creative Commons Attribution 4.0 International "
    '(<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>) licence. '
    "ECMWF does not accept any liability whatsoever for any error or omission in the data, "
    "their availability, or for any loss or damage arising from their use."
)
DISCLAIMER_HTML = html.escape(DISCLAIMER)


def render_html(
    ensemble: Ensemble,
    path: Path,
    panel_keys: Sequence[str] = DEFAULT_PANELS,
    title: str = "Ensemble meteogram",
    now: datetime | None = None,
    options: RenderOptions | None = None,
) -> go.Figure:
    """Write a standalone HTML page; plotly.js is loaded from its CDN."""
    options = options or RenderOptions()
    styles = assign_styles(ensemble.models)
    tz = ZoneInfo(ensemble.timezone)
    now = now or datetime.now(tz)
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
        for layer in panel.layers:
            _add_layer(fig, row, layer, panel, ensemble, styles[layer.model], in_legend)
        _scale_y(fig, row, panel)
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

    legend_rows = -(-len(styles) // LEGEND_COLUMNS)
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
        hoverformat="%a %d.%m. %H:%M",
        tickformat="%H:%M\n%a %d.%m.",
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
    path.write_text(_page(title, chart, page_notes(ensemble.models)), encoding="utf-8")
    return fig


def page_notes(models: Sequence[str]) -> str:
    """ECMWF's statement where ECMWF data is shown, then the disclaimer."""
    notes = [ECMWF_STATEMENT] if "ECMWF" in data_sources(models) else []
    return " ".join([*notes, DISCLAIMER_HTML])


def _page(title: str, chart: str, notes: str) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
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


def credit_links(text: str) -> str:
    """Link the data provider and licence names, as CC BY asks for links next to the data."""
    for name, url in LINKS.items():
        text = text.replace(name, f'<a href="{url}">{name}</a>')
    return text


def _wall(times: pd.DatetimeIndex | pd.Timestamp) -> pd.DatetimeIndex | pd.Timestamp:
    """Local wall-clock time without zone: plotly.js has no time zone support."""
    return times.tz_localize(None)


def _add_layer(
    fig: go.Figure,
    row: int,
    layer: Spread | Curve,
    panel: PanelData,
    ensemble: Ensemble,
    style: ModelStyle,
    in_legend: set[str],
) -> None:
    common = {
        "legendgroup": layer.model,
        "name": legend_label(ensemble, layer.model, style),
        "showlegend": layer.model not in in_legend,
        "mode": "lines",
    }
    in_legend.add(layer.model)
    line = {"color": style.color, "width": 2, "dash": style.dash}
    if isinstance(layer, Curve):
        values = layer.values.dropna()
        fig.add_trace(
            go.Scatter(
                x=_wall(values.index),
                y=values,
                line={**line, "shape": "vh" if layer.hourly_sum else "linear"},
                hovertemplate=f"{style.label}: %{{y:.0f}} {panel.unit}<extra></extra>",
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
    fig.add_trace(
        go.Scatter(
            x=x,
            y=frame["median"],
            line=line,
            customdata=frame.drop(columns="median").to_numpy(),
            hovertemplate=(
                f"{style.label}: <b>%{{y:.1f}}</b> {panel.unit} ({ranges})<extra></extra>"
            ),
            **common,
        ),
        row=row,
        col=1,
    )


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
