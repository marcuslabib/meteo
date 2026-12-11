"""Render a multi-panel ensemble meteogram as PNG, SVG or PDF with matplotlib."""

from __future__ import annotations

import math
import textwrap
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib.dates as mdates
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from meteogram.ensemble import Ensemble
from meteogram.models import ModelStyle, assign_styles
from meteogram.panels import (
    DEFAULT_PANELS,
    Curve,
    PanelData,
    RenderOptions,
    Spread,
    Strip,
    build_panel,
    footer,
    heading,
    legend_label,
)
from meteogram.solar import night_intervals
from meteogram.theme import (
    AXIS,
    BAND_ALPHA,
    CLOUD_CLEAR,
    CLOUD_OVERCAST,
    GRID,
    INK,
    INK_SECONDARY,
    NIGHT,
)

CLOUD_CMAP = LinearSegmentedColormap.from_list("cloud", [CLOUD_CLEAR, CLOUD_OVERCAST])

LINE_WIDTH = 1.6
TITLE_INCHES = 0.4
LEGEND_ROW_INCHES = 0.26
LEGEND_COLUMNS = 3
FOOTER_CHARS = 170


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
    tz = ZoneInfo(ensemble.timezone)
    now = now or datetime.now(tz)
    panels = [build_panel(key, ensemble, options) for key in panel_keys]
    nights = night_intervals(
        ensemble.time[0], ensemble.time[-1], ensemble.latitude, ensemble.longitude
    )
    show_now = ensemble.time[0] <= now <= ensemble.time[-1]

    heights = [panel.height for panel in panels]
    legend_rows = math.ceil(len(styles) / LEGEND_COLUMNS)
    header = TITLE_INCHES + LEGEND_ROW_INCHES * legend_rows + 0.1
    fig_height = header + 1.2 + 1.9 * sum(heights)
    fig = Figure(figsize=(12, fig_height), layout="constrained")
    # Constrained layout does not keep a suptitle clear of a figure legend, so title and
    # legend are placed by hand in a header strip that the layout engine leaves alone.
    fig.get_layout_engine().set(rect=(0, 0, 1, 1 - header / fig_height))
    axes = fig.subplots(len(panels), 1, sharex=True, height_ratios=heights, squeeze=False)[:, 0]

    for ax, panel in zip(axes, panels, strict=True):
        _style_panel(ax, panel)
        if panel.strips:
            _draw_strips(ax, panel.strips, styles)
        else:
            _draw_lines(ax, panel, styles)
            _scale_y(ax, panel)
            for start, end in nights:
                ax.axvspan(start, end, color=NIGHT, lw=0, zorder=0)
        if panel.reference is not None:
            ax.axvline(panel.reference, color=INK_SECONDARY, lw=1, zorder=4)
        if show_now:
            ax.axvline(now, color=INK, lw=1, ls=(0, (2, 2)), zorder=4)

    if show_now:
        axes[0].annotate(
            "now",
            (now, 1),
            xycoords=("data", "axes fraction"),
            xytext=(3, -3),
            textcoords="offset points",
            va="top",
            fontsize=8,
            color=INK,
        )

    _format_time_axis(axes[-1], ensemble.time, tz)
    _legend(fig, ensemble, styles, top=1 - TITLE_INCHES / fig_height)
    fig.text(
        0.01,
        1 - 0.12 / fig_height,
        heading(title, now),
        ha="left",
        va="top",
        fontsize=12,
        color=INK,
    )
    footer_lines = (textwrap.fill(line, FOOTER_CHARS) for line in footer(ensemble).split("\n"))
    fig.supxlabel("\n".join(footer_lines), fontsize=8, color=INK_SECONDARY)

    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, facecolor="white")
    return fig


def _draw_lines(ax: Axes, panel: PanelData, styles: dict[str, ModelStyle]) -> None:
    for layer in panel.layers:
        style = styles[layer.model]
        if isinstance(layer, Spread):
            ax.fill_between(
                layer.low.index, layer.low, layer.high, color=style.color, alpha=BAND_ALPHA, lw=0
            )
            ax.plot(layer.median.index, layer.median, color=style.color, ls=style.linestyle)
        elif isinstance(layer, Curve):
            ax.plot(
                layer.values.index,
                layer.values,
                color=style.color,
                ls=style.linestyle,
                drawstyle="steps-pre" if layer.hourly_sum else "default",
            )
    for line in ax.get_lines():
        line.set_linewidth(LINE_WIDTH)


def _draw_strips(ax: Axes, strips: list[Strip], styles: dict[str, ModelStyle]) -> None:
    rows = len(strips)
    for row, strip in enumerate(strips):
        bottom = rows - 1 - row + 0.1
        times = strip.values.index
        half_hour = pd.Timedelta(minutes=30)
        edges = times.append(times[-1:] + 2 * half_hour) - half_hour
        ax.pcolormesh(
            mdates.date2num(edges.to_pydatetime()),
            [bottom, bottom + 0.8],
            strip.values.to_numpy()[None, :],
            cmap=CLOUD_CMAP,
            vmin=0,
            vmax=100,
            shading="flat",
        )
        ax.axhspan(bottom, bottom + 0.8, fill=False, edgecolor=AXIS, lw=0.6)
        ax.text(
            0.003,
            bottom + 0.4,
            styles[strip.model].label,
            transform=ax.get_yaxis_transform(),
            va="center",
            ha="left",
            fontsize=7,
            color=INK,
            bbox={"boxstyle": "square,pad=0.15", "fc": "white", "ec": "none", "alpha": 0.8},
            zorder=5,
        )
    ax.set_ylim(0, rows)
    ax.set_yticks([])
    ax.grid(False, axis="y")
    ax.spines["left"].set_visible(False)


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
    if panel.y_range is not None:
        ax.set_ylim(*panel.y_range)
        ax.set_yticks([0, 25, 50, 75, 100])
    elif panel.y_floor_zero:
        top = panel.y_top if panel.y_top is not None else max(ax.get_ylim()[1], 1.0)
        ax.set_ylim(-0.03 * top, top)


def _format_time_axis(ax: Axes, time: pd.DatetimeIndex, tz: ZoneInfo) -> None:
    ax.set_xlim(time[0], time[-1])
    days = (time[-1] - time[0]).total_seconds() / 86400
    ax.xaxis.set_major_locator(mdates.DayLocator(tz=tz))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%a %d.%m.", tz=tz))
    if days <= 5:
        ax.xaxis.set_minor_locator(mdates.HourLocator(byhour=(6, 12, 18), tz=tz))
        ax.xaxis.set_minor_formatter(mdates.DateFormatter("%H", tz=tz))
    else:
        ax.xaxis.set_minor_locator(mdates.HourLocator(byhour=(12,), tz=tz))
    ax.tick_params(axis="x", which="major", labelsize=8.5, labelcolor=INK, pad=12)
    ax.tick_params(axis="x", which="minor", labelsize=7, pad=2)
    for label in ax.get_xticklabels(which="major"):
        label.set_horizontalalignment("left")


def _legend(fig: Figure, ensemble: Ensemble, styles: dict[str, ModelStyle], top: float) -> None:
    handles = [
        (
            Patch(color=style.color, alpha=BAND_ALPHA, lw=0),
            Line2D([], [], color=style.color, ls=style.linestyle, lw=LINE_WIDTH),
        )
        for style in styles.values()
    ]
    labels = [legend_label(ensemble, model, style) for model, style in styles.items()]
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
