"""What each meteogram panel shows, independent of how it is rendered."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from meteogram.ensemble import Ensemble
from meteogram.models import ModelStyle, chart_licence, data_sources
from meteogram.stats import accumulate, exceedance_probability, quantiles

BAND = (0.1, 0.9)
PRECIP_THRESHOLD_MM = 0.1
PRECIP_SCALE_HOURS = 12
ZOOM_MIN_TOP = 0.1
"""Panel unit: 0.1 mm of rain, or 0.1 cm of snow (Open-Meteo: 7 cm snow = 10 mm water)."""
STRIP_ROW_HEIGHT = 0.14


@dataclass(frozen=True)
class RenderOptions:
    precip_from: pd.Timestamp | None = None
    """Accumulate precipitation from this time step of the data on (None: from the start)."""


@dataclass(frozen=True)
class Spread:
    """Ensemble median with the ``BAND`` quantile range."""

    model: str
    low: pd.Series
    median: pd.Series
    high: pd.Series


@dataclass(frozen=True)
class Curve:
    model: str
    values: pd.Series
    hourly_sum: bool = False
    """Each value covers the hour ending at its time stamp (drawn as steps)."""


@dataclass(frozen=True)
class Strip:
    """One model's row in a heat strip; values span 0..100."""

    model: str
    values: pd.Series


def parse_local_time(value: str | datetime, timezone: str) -> pd.Timestamp:
    """``now`` or a date and time; without a UTC offset it is read as local time in ``timezone``.

    Raises ValueError if ``value`` is not a date and time.
    """
    if isinstance(value, str) and value.strip().lower() == "now":
        return pd.Timestamp.now(tz=timezone)
    when = pd.Timestamp(value)
    if pd.isna(when):
        raise ValueError(f"not a date and time: {value!r}")
    if when.tzinfo is None:
        return when.tz_localize(timezone, ambiguous=True, nonexistent="shift_forward")
    return when.tz_convert(timezone)


def resolve_precip_from(value: str | datetime | None, ensemble: Ensemble) -> pd.Timestamp | None:
    """Time step to accumulate precipitation from, snapped to the hour at or before ``value``.

    None, as if no reference were given, when ``value`` is None or lies outside the forecast,
    so a fixed date in a configuration expires instead of failing once the data moves past it.
    """
    if value is None:
        return None
    when = parse_local_time(value, ensemble.timezone)
    if not ensemble.time[0] <= when <= ensemble.time[-1]:
        return None
    return ensemble.step_at_or_before(when)


Layer = Spread | Curve | Strip
Build = Callable[[Ensemble, RenderOptions], list[Layer]]


@dataclass(frozen=True)
class Panel:
    title: str
    """May contain ``{unit}`` (response unit of the first variable) and ``{since}``."""
    variables: tuple[str, ...]
    build: Build
    height: float = 1.0
    percent_axis: bool = False
    floor_zero: bool = False
    uses_precip_from: bool = False
    unit: str | None = None


@dataclass(frozen=True)
class PanelData:
    title: str
    unit: str
    layers: list[Layer]
    height: float
    y_range: tuple[float, float] | None = None
    y_floor_zero: bool = False
    y_top: float | None = None
    """Top of the y-axis when zooming in after ``reference``."""
    reference: pd.Timestamp | None = None

    @property
    def strips(self) -> list[Strip]:
        return [layer for layer in self.layers if isinstance(layer, Strip)]


def _spreads(
    variable: str,
    transform: Callable[[pd.DataFrame, RenderOptions], pd.DataFrame] | None = None,
) -> Build:
    def build(ensemble: Ensemble, options: RenderOptions) -> list[Layer]:
        layers: list[Layer] = []
        for model in ensemble.models_for(variable):
            members = ensemble.members(variable, model)
            if transform is not None:
                members = transform(members, options)
            q = quantiles(members, (BAND[0], 0.5, BAND[1]))
            layers.append(Spread(model, q[BAND[0]], q[0.5], q[BAND[1]]))
        return layers

    return build


def _accumulated(variable: str) -> Build:
    return _spreads(variable, lambda members, options: accumulate(members, options.precip_from))


def _probability(variable: str, threshold: float) -> Build:
    def build(ensemble: Ensemble, options: RenderOptions) -> list[Layer]:
        return [
            Curve(
                model,
                exceedance_probability(ensemble.members(variable, model), threshold) * 100,
                hourly_sum=True,
            )
            for model in ensemble.models_for(variable)
        ]

    return build


def _mean_strips(variable: str) -> Build:
    def build(ensemble: Ensemble, options: RenderOptions) -> list[Layer]:
        return [
            Strip(model, ensemble.members(variable, model).mean(axis=1))
            for model in ensemble.models_for(variable)
        ]

    return build


PANELS: dict[str, Panel] = {
    "temperature": Panel(
        "Temperature 2 m ({unit})", ("temperature_2m",), _spreads("temperature_2m"), height=1.4
    ),
    "precipitation_probability": Panel(
        f"Probability of precipitation ≥ {PRECIP_THRESHOLD_MM} mm/h (%)",
        ("precipitation",),
        _probability("precipitation", PRECIP_THRESHOLD_MM),
        percent_axis=True,
        unit="%",
    ),
    "precipitation_accumulated": Panel(
        "Accumulated precipitation{since} ({unit})",
        ("precipitation",),
        _accumulated("precipitation"),
        floor_zero=True,
        uses_precip_from=True,
    ),
    "cloud_cover": Panel(
        "Cloud cover, ensemble mean (light = clear, dark = overcast)",
        ("cloud_cover",),
        _mean_strips("cloud_cover"),
    ),
    "wind_speed": Panel(
        "Wind speed 10 m ({unit})", ("wind_speed_10m",), _spreads("wind_speed_10m"), floor_zero=True
    ),
    "wind_gusts": Panel(
        "Wind gusts 10 m ({unit})", ("wind_gusts_10m",), _spreads("wind_gusts_10m"), floor_zero=True
    ),
    "snowfall_accumulated": Panel(
        "Accumulated snowfall{since} ({unit})",
        ("snowfall",),
        _accumulated("snowfall"),
        floor_zero=True,
        uses_precip_from=True,
    ),
    "pressure": Panel(
        "Pressure at sea level ({unit})", ("pressure_msl",), _spreads("pressure_msl")
    ),
}

DEFAULT_PANELS = (
    "temperature",
    "precipitation_probability",
    "precipitation_accumulated",
    "cloud_cover",
    "wind_speed",
    "wind_gusts",
)


def required_variables(panel_keys: Sequence[str]) -> list[str]:
    return list(dict.fromkeys(v for key in panel_keys for v in PANELS[key].variables))


def missing_variables(ensemble: Ensemble, panel_keys: Sequence[str]) -> list[str]:
    return [v for v in required_variables(panel_keys) if v not in ensemble.data]


def build_panel(key: str, ensemble: Ensemble, options: RenderOptions) -> PanelData:
    panel = PANELS[key]
    layers = panel.build(ensemble, options)
    unit = panel.unit or ensemble.units.get(panel.variables[0], "")
    reference = options.precip_from if panel.uses_precip_from else None
    since = f" since {reference:%a %d.%m. %H:%M}" if reference is not None else ""
    strips = sum(isinstance(layer, Strip) for layer in layers)
    return PanelData(
        title=panel.title.format(unit=unit, since=since),
        unit=unit,
        layers=layers,
        height=0.25 + STRIP_ROW_HEIGHT * strips if strips else panel.height,
        y_range=(-4, 104) if panel.percent_axis else None,
        y_floor_zero=panel.floor_zero,
        y_top=_zoom_top(layers, reference) if reference is not None else None,
        reference=reference,
    )


def _zoom_top(layers: list[Layer], start: pd.Timestamp) -> float | None:
    end = start + pd.Timedelta(hours=PRECIP_SCALE_HOURS)
    highs = [layer.high.loc[start:end] for layer in layers if isinstance(layer, Spread)]
    if not highs:
        return None
    top = pd.concat(highs).max()
    # Sums only grow, so the highest band fills the panel exactly at ``end`` and runs off
    # the top afterwards.
    return max(float(top), ZOOM_MIN_TOP) if pd.notna(top) else None


def legend_label(ensemble: Ensemble, model: str, style: ModelStyle) -> str:
    label = f"{style.label} ({ensemble.member_count(model)})"
    run = ensemble.runs.get(model)
    return f"{label} · run {run:%d.%m. %H}Z" if run is not None else label


def heading(title: str, now: datetime) -> str:
    return f"{title} · generated {now:%a %d.%m.%Y %H:%M %Z}"


def footer(ensemble: Ensemble) -> str:
    """Two lines: how to read the chart, then the data credit the licences require."""
    legend = (
        f"Lines: ensemble median · shading: {BAND[0]:.0%}–{BAND[1]:.0%} of members · "
        "(n) = members · grey background: night · "
        f"grid point {format_coords(ensemble.latitude, ensemble.longitude)}, "
        f"{ensemble.elevation:.0f} m · times {ensemble.timezone}"
    )
    return f"{legend}\n{data_credit(ensemble.models)}"


def format_coords(latitude: float, longitude: float) -> str:
    ns = "N" if latitude >= 0 else "S"
    ew = "E" if longitude >= 0 else "W"
    return f"{abs(latitude):.2f}°{ns} {abs(longitude):.2f}°{ew}"


def data_credit(models: Sequence[str]) -> str:
    sources = data_sources(models)
    based_on = f", based on data from {', '.join(sources)}" if sources else ""
    return (
        f"Weather data by Open-Meteo.com (CC BY 4.0){based_on}; "
        f"ensemble statistics computed from it · chart licensed {chart_licence(models)}"
    )
