"""Render a multi-panel ensemble meteogram as PNG, SVG or PDF with matplotlib."""

from __future__ import annotations

import math
import re
import textwrap
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import matplotlib.dates as mdates
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from meteogram.ensemble import Ensemble
from meteogram.favicon import INLINE_LINK
from meteogram.models import ModelStyle, assign_styles
from meteogram.panels import (
    DEFAULT_PANELS,
    DISCLAIMER,
    HOUR,
    Dots,
    PanelData,
    RenderOptions,
    Spread,
    attribution,
    build_panel,
    consensus_label,
    heading,
    image_footer,
    legend_label,
)
from meteogram.solar import night_intervals
from meteogram.theme import AXIS, BAND_ALPHAS, CONSENSUS, GRID, INK, INK_SECONDARY, NIGHT

LINE_WIDTH = 1.6
DOT_SIZE = 3.5
"""Marker diameter in points."""
TITLE_INCHES = 0.4
LEGEND_ROW_INCHES = 0.26
LEGEND_COLUMNS = 3
FOOTER_CHARS = 170
FOOTER_LINE_INCHES = 0.135
"""Height of one 8 pt footer line."""
DATE_LABEL_SPAN = 0.07
"""Share of the time axis that a date label takes."""

_SVG_ROOT = re.compile(r"<svg\b[^>]*>")


def render(
    ensemble: Ensemble,
    path: Path,
    panel_keys: Sequence[str] = DEFAULT_PANELS,
    title: str = "Ensemble meteogram",
    now: datetime | None = None,
    options: RenderOptions | None = None,
) -> Figure:
    options = options or RenderOptions()
    styles = assign_styles(ensemble.models)
    now = now or datetime.now(UTC)
    panels = [build_panel(key, ensemble, options) for key in panel_keys]
    nights = night_intervals(
        ensemble.time[0], ensemble.time[-1], ensemble.latitude, ensemble.longitude
    )
    show_now = ensemble.time[0] <= now <= ensemble.time[-1]

    heights = [panel.height for panel in panels]
    footer_text = "\n".join(
        textwrap.fill(line, FOOTER_CHARS, break_on_hyphens=False) for line in image_footer(ensemble)
    )
    consensus = any(panel.consensus is not None for panel in panels)
    legend_rows = math.ceil((len(styles) + consensus) / LEGEND_COLUMNS)
    header = TITLE_INCHES + LEGEND_ROW_INCHES * legend_rows + 0.1
    footer_inches = FOOTER_LINE_INCHES * (footer_text.count("\n") + 1)
    fig_height = header + 0.93 + footer_inches + 1.9 * sum(heights)
    fig = Figure(figsize=(12, fig_height), layout="constrained")
    # Constrained layout does not keep a suptitle clear of a figure legend, so title and
    # legend are placed by hand in a header strip that the layout engine leaves alone.
    fig.get_layout_engine().set(rect=(0, 0, 1, 1 - header / fig_height))
    axes = fig.subplots(len(panels), 1, sharex=True, height_ratios=heights, squeeze=False)[:, 0]

    for ax, panel in zip(axes, panels, strict=True):
        _style_panel(ax, panel)
        _draw_lines(ax, panel, styles)
        _scale_y(ax, panel)
        for start, end in nights:
            ax.axvspan(start, end, color=NIGHT, lw=0, zorder=0)
        if panel.reference is not None:
            ax.axvline(panel.reference, color=INK_SECONDARY, lw=1, zorder=4)
        if show_now:
            ax.axvline(now, color=INK, lw=1, ls=(0, (2, 2)), zorder=4)

    _format_time_axis(axes[-1], ensemble.time)
    dots = any(
        isinstance(layer, Dots) or layer.mid_hour for panel in panels for layer in panel.layers
    )
    _legend(fig, ensemble, styles, 1 - TITLE_INCHES / fig_height, dots, consensus)
    fig.text(
        0.01,
        1 - 0.12 / fig_height,
        heading(title, now),
        ha="left",
        va="top",
        fontsize=12,
        color=INK,
    )
    fig.supxlabel(footer_text, fontsize=8, color=INK_SECONDARY)

    save_chart(fig, path, title, ensemble.models)
    return fig


def save_chart(
    fig: Figure, path: Path, title: str, models: Sequence[str], icon_links: str = INLINE_LINK
) -> None:
    """Save with the title, credit, licences and disclaimer also in the file's metadata.

    An SVG also gets ``icon_links``, for the browser tab of a chart that is opened on its own.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, facecolor="white", metadata=_metadata(path.suffix, title, models))
    if path.suffix.lower() == ".svg":
        path.write_text(_with_icon(path.read_text(encoding="utf-8"), icon_links), encoding="utf-8")


def _with_icon(svg: str, icon_links: str) -> str:
    # WebKit reads icon links only from an HTML head directly below the root element.
    head = f'<head xmlns="http://www.w3.org/1999/xhtml">{icon_links}</head>'
    start = _SVG_ROOT.search(svg).end()
    return f"{svg[:start]}\n {head}{svg[start:]}"


def _metadata(suffix: str, title: str, models: Sequence[str]) -> dict[str, str] | None:
    rights = ". ".join(line.removesuffix(".") for line in attribution(models))
    # Each backend accepts only its own keys: PNG text chunks, SVG Dublin Core, PDF Info.
    match suffix.lower():
        case ".png":
            return {"Title": title, "Copyright": rights, "Disclaimer": DISCLAIMER}
        case ".svg":
            return {"Title": title, "Rights": rights, "Description": DISCLAIMER}
        case ".pdf":
            return {"Title": title, "Subject": f"{rights}. {DISCLAIMER}"}
    return None


def _draw_lines(ax: Axes, panel: PanelData, styles: dict[str, ModelStyle]) -> None:
    if panel.consensus is not None:
        hours = panel.consensus.index
        edges = (hours + HOUR / 2).insert(0, hours[0] - HOUR / 2)
        heights = [*panel.consensus, panel.consensus.iloc[-1]]
        ax.plot(edges, heights, color=CONSENSUS, drawstyle="steps-post")
    for layer in panel.layers:
        style = styles[layer.model]
        if isinstance(layer, Spread):
            for band, alpha in zip(layer.bands, BAND_ALPHAS, strict=True):
                ax.fill_between(
                    band.low.index, band.low, band.high, color=style.color, alpha=alpha, lw=0
                )
            median = {"ls": "none", **_dots(style)} if layer.mid_hour else {"ls": style.linestyle}
            ax.plot(layer.median.index, layer.median, color=style.color, **median)
        elif isinstance(layer, Dots):
            ax.plot(layer.values.index, layer.values, color=style.color, ls="none", **_dots(style))
    for line in ax.get_lines():
        line.set_linewidth(LINE_WIDTH)


def _dots(style: ModelStyle) -> dict[str, object]:
    return {"marker": style.marker, "markersize": DOT_SIZE, "markeredgewidth": 0}


def _style_panel(ax: Axes, panel: PanelData) -> None:
    ax.set_title(panel.title, loc="left", fontsize=9.5, color=INK, pad=4)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(AXIS)
    ax.tick_params(colors=INK_SECONDARY, labelsize=8, which="both")
    ax.grid(True, which="major", color=GRID, lw=0.8)
    ax.grid(True, which="minor", axis="x", color=GRID, lw=0.5, ls=(0, (2, 3)))
    ax.set_axisbelow(True)


def _scale_y(ax: Axes, panel: PanelData) -> None:
    if panel.y_axis is not None:
        ax.set_ylim(*panel.y_axis.range)
        ax.set_yticks(panel.y_axis.ticks)
    elif panel.y_floor_zero:
        top = panel.y_top if panel.y_top is not None else max(ax.get_ylim()[1], 1.0)
        ax.set_ylim(-0.03 * top, top)


def _format_time_axis(ax: Axes, time: pd.DatetimeIndex) -> None:
    ax.set_xlim(time[0], time[-1])
    span = time[-1] - time[0]
    days = span.total_seconds() / 86400
    room = DATE_LABEL_SPAN * span
    dates = pd.date_range(time[0].ceil("D"), time[-1], freq="D")
    # A chart that starts within a day names that day at its left edge, unless the next
    # date follows too closely for both labels. A date too close to the right edge for its
    # label, which would stick out of the chart, keeps its tick only.
    if dates.empty or dates[0] - time[0] >= room:
        dates = dates.insert(0, time[0])
    labels = [f"{date:%a %d.%m.}" if time[-1] - date >= room else "" for date in dates]
    ax.set_xticks(mdates.date2num(dates.to_pydatetime()), labels)
    hours = (6, 12, 18) if days <= 5 else (12,)
    ax.xaxis.set_minor_locator(mdates.HourLocator(byhour=hours, tz=UTC))
    ax.xaxis.set_minor_formatter(mdates.DateFormatter("%HZ", tz=UTC))
    ax.tick_params(axis="x", which="major", labelsize=8.5, labelcolor=INK, pad=12)
    ax.tick_params(axis="x", which="minor", labelsize=7, pad=2)
    for label in ax.get_xticklabels(which="major"):
        label.set_horizontalalignment("left")


def _legend(
    fig: Figure,
    ensemble: Ensemble,
    styles: dict[str, ModelStyle],
    top: float,
    dots: bool,
    consensus: bool,
) -> None:
    handles: list[object] = [
        (
            *(Patch(color=style.color, alpha=alpha, lw=0) for alpha in BAND_ALPHAS),
            Line2D(
                [],
                [],
                color=style.color,
                ls=style.linestyle,
                lw=LINE_WIDTH,
                **(_dots(style) if dots else {}),
            ),
        )
        for style in styles.values()
    ]
    labels = [legend_label(ensemble, model, style) for model, style in styles.items()]
    if consensus:
        handles.append(Line2D([], [], color=CONSENSUS, lw=LINE_WIDTH))
        labels.append(consensus_label(ensemble))
    fig.legend(
        handles,
        labels,
        loc="upper left",
        bbox_to_anchor=(0.005, top),
        borderaxespad=0,
        ncols=min(len(labels), LEGEND_COLUMNS),
        frameon=False,
        fontsize=8.5,
        labelcolor=INK,
        handlelength=3,
    )
