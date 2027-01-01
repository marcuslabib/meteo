"""What each meteogram panel shows, independent of how it is rendered."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import TypeVar

import pandas as pd

from meteogram.ensemble import Ensemble
from meteogram.models import (
    LICENCE_URLS,
    ModelStyle,
    chart_licence,
    data_sources,
    source_credit,
)
from meteogram.stats import accumulate, exceedance_probability, quantiles

BANDS = ((0.05, 0.95), (0.1, 0.9))
"""Quantile ranges shaded around the median, outermost first."""
HOUR = pd.Timedelta(hours=1)
PRECIP_SCALE_HOURS = 12
HOUR_STAMP = "%d.%m. %HZ"
"""A full hour, as ``01.01. 06Z``. Every time shown is in UTC and says so with its Z."""
MINUTE_STAMP = "%d.%m.%Y %H:%MZ"
"""The moment a chart was made, with its year: ``01.01.2027 16:52Z``."""
ACCUMULATED_UNTIL = "Accumulated until {time}"
ZOOM_MIN_TOP = 0.1
"""Panel unit: 0.1 mm of rain, or 0.1 cm of snow (Open-Meteo: 7 cm snow = 10 mm water)."""
PERCENT_PER_OKTA = 12.5
DISCLAIMER = (
    "Not an official weather forecast. Provided as is, without any warranty; "
    "do not rely on it for safety-relevant decisions."
)
# The wording ECMWF's terms (apps.ecmwf.int/datasets/licences/general/) require wherever its
# data is used: statement, source, licence statement and disclaimer.
ECMWF_STATEMENT = (
    "This service is based on data and products of the European Centre for Medium-Range "
    "Weather Forecasts (ECMWF). Source: www.ecmwf.int. This ECMWF data is published under a "
    "Creative Commons Attribution 4.0 International (CC BY 4.0) licence. ECMWF does not "
    "accept any liability whatsoever for any error or omission in the data, their "
    "availability, or for any loss or damage arising from their use."
)


@dataclass(frozen=True)
class YAxis:
    range: tuple[float, float]
    ticks: tuple[float, ...]


PERCENT_AXIS = YAxis((-4, 104), (0, 25, 50, 75, 100))
OKTA_AXIS = YAxis((-0.32, 8.32), (0, 2, 4, 6, 8))


@dataclass(frozen=True)
class RenderOptions:
    precip_from: pd.Timestamp | None = None
    """Accumulate precipitation from this time step of the data on (None: from the start)."""


@dataclass(frozen=True)
class Band:
    levels: tuple[float, float]
    low: pd.Series
    high: pd.Series


@dataclass(frozen=True)
class Spread:
    """Ensemble median with one band per ``BANDS`` range, outermost first."""

    model: str
    median: pd.Series
    bands: tuple[Band, ...]
    mid_hour: bool = False
    """Indexed by the middle of the hour each value covers; the median is drawn as dots."""


@dataclass(frozen=True)
class Dots:
    """One value per hour, drawn as a dot at the middle of the hour it covers."""

    model: str
    values: pd.Series
    """Indexed by the middle of the hour."""


def _is_now(value: str | datetime) -> bool:
    return isinstance(value, str) and value.strip().lower() == "now"


def stamp(when: datetime, pattern: str = HOUR_STAMP) -> str:
    return pd.Timestamp(when).tz_convert("UTC").strftime(pattern)


def parse_time(value: str | datetime, now: pd.Timestamp | None = None) -> pd.Timestamp:
    """A date and time, as UTC; without a UTC offset it is read as UTC.

    ``now`` is the start of the current hour. Any other text must be in ISO 8601 form
    (``2027-01-02T09:00Z``), so that no date is ever read month first, as pandas reads
    ``02.01.2027``. Raises ValueError if ``value`` is neither.
    """
    if _is_now(value):
        now = now if now is not None else pd.Timestamp.now(tz="UTC")
        return now.tz_convert("UTC").floor("h")
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.strip())
        except ValueError:
            raise ValueError(
                f"not a date and time in ISO form, such as 2027-01-02T09:00Z: {value!r}"
            ) from None
    when = pd.Timestamp(value)
    if pd.isna(when):
        raise ValueError(f"not a date and time: {value!r}")
    return when.tz_localize("UTC") if when.tzinfo is None else when.tz_convert("UTC")


def resolve_precip_from(
    value: str | datetime | None, ensemble: Ensemble, now: pd.Timestamp | None = None
) -> pd.Timestamp | None:
    """Time step to accumulate precipitation from; ``now`` is the start of the current hour.

    None, as if no reference were given, when ``value`` is None or lies outside the forecast,
    so a fixed date in a configuration expires instead of failing once the data moves past it.

    Raises ValueError unless ``value`` is ``now`` or a full hour in UTC, also outside the
    forecast: the data is hourly sums, so a sum cannot start within an hour.
    """
    if value is None:
        return None
    when = parse_time(value, now)
    if when != when.floor("h"):
        raise ValueError(f"not a full hour in UTC: {value!r}")
    if not ensemble.time[0] <= when <= ensemble.time[-1]:
        return None
    return ensemble.step_at_or_before(when)


Layer = Spread | Dots
_Table = TypeVar("_Table", pd.Series, pd.DataFrame)
Build = Callable[[Ensemble, RenderOptions], list[Layer]]


@dataclass(frozen=True)
class Panel:
    title: str
    """May contain ``{unit}`` (response unit of the first variable) and ``{since}``."""
    variables: tuple[str, ...]
    build: Build
    height: float = 1.0
    y_axis: YAxis | None = None
    floor_zero: bool = False
    uses_precip_from: bool = False
    unit: str | None = None
    hover_title: str | None = None
    """Heading over the values of one time step, with ``{time}``. None: the time alone."""
    consensus: Callable[[pd.DataFrame], pd.Series] | None = None
    """Statistic of the first variable over the members of all models together, for a panel
    whose values cover the hour ending at their time stamp."""


@dataclass(frozen=True)
class PanelData:
    title: str
    unit: str
    layers: list[Layer]
    height: float
    y_axis: YAxis | None = None
    y_floor_zero: bool = False
    y_top: float | None = None
    """Top of the y-axis when zooming in after ``reference``."""
    reference: pd.Timestamp | None = None
    hover_title: str | None = None
    """See ``Panel.hover_title``; for renderers that show the values of one time step."""
    consensus: pd.Series | None = None
    """One value per hour over the members of all models, each member weighing the same, so
    a model with more members counts for more. Indexed by the middle of the hour and drawn
    as a grey step over that hour. None for a single model."""


def _mid_hour(values: _Table) -> _Table:
    """Move values that cover the hour ending at their time stamp to the middle of that hour."""
    return values.set_axis(values.index - HOUR / 2)


def _spreads(
    variable: str,
    transform: Callable[[pd.DataFrame, RenderOptions], pd.DataFrame] | None = None,
    preceding_hour: bool = False,
) -> Build:
    def build(ensemble: Ensemble, options: RenderOptions) -> list[Layer]:
        layers: list[Layer] = []
        for model in ensemble.models_for(variable):
            members = ensemble.members(variable, model)
            if transform is not None:
                members = transform(members, options)
            q = quantiles(members, (0.5, *(level for band in BANDS for level in band)))
            if preceding_hour:
                q = _mid_hour(q)
            bands = tuple(Band((lo, hi), q[lo], q[hi]) for lo, hi in BANDS)
            layers.append(Spread(model, q[0.5], bands, mid_hour=preceding_hour))
        return layers

    return build


def _accumulated(variable: str) -> Build:
    return _spreads(variable, lambda members, options: accumulate(members, options.precip_from))


def _dots(variable: str, statistic: Callable[[pd.DataFrame], pd.Series]) -> Build:
    def build(ensemble: Ensemble, options: RenderOptions) -> list[Layer]:
        return [
            Dots(model, _mid_hour(statistic(ensemble.members(variable, model))))
            for model in ensemble.models_for(variable)
        ]

    return build


def _precipitation_probability(threshold_mm: float) -> Panel:
    def percent(members: pd.DataFrame) -> pd.Series:
        return exceedance_probability(members, threshold_mm) * 100

    return Panel(
        f"Probability of precipitation ≥ {threshold_mm} mm/h (%)",
        ("precipitation",),
        _dots("precipitation", percent),
        y_axis=PERCENT_AXIS,
        unit="%",
        consensus=percent,
    )


def _median(members: pd.DataFrame) -> pd.Series:
    return quantiles(members, (0.5,))[0.5]


PANELS: dict[str, Panel] = {
    "temperature": Panel(
        "Temperature 2 m ({unit})", ("temperature_2m",), _spreads("temperature_2m"), height=1.4
    ),
    "precipitation_probability": _precipitation_probability(0.1),
    "precipitation_probability_05mm": _precipitation_probability(0.5),
    "precipitation_accumulated": Panel(
        "Accumulated precipitation{since} ({unit})",
        ("precipitation",),
        _accumulated("precipitation"),
        floor_zero=True,
        uses_precip_from=True,
        hover_title=ACCUMULATED_UNTIL,
    ),
    "cloud_cover": Panel(
        "Cloud cover ({unit})",
        ("cloud_cover",),
        _spreads("cloud_cover", lambda members, options: members / PERCENT_PER_OKTA),
        y_axis=OKTA_AXIS,
        unit="okta",
    ),
    "wind_speed": Panel(
        "Wind speed 10 m ({unit})", ("wind_speed_10m",), _spreads("wind_speed_10m"), floor_zero=True
    ),
    "wind_gusts": Panel(
        "Wind gusts 10 m ({unit})",
        ("wind_gusts_10m",),
        _spreads("wind_gusts_10m", preceding_hour=True),
        floor_zero=True,
        consensus=_median,
    ),
    "snowfall_accumulated": Panel(
        "Accumulated snowfall{since} ({unit})",
        ("snowfall",),
        _accumulated("snowfall"),
        floor_zero=True,
        uses_precip_from=True,
        hover_title=ACCUMULATED_UNTIL,
    ),
    "pressure": Panel(
        "Pressure at sea level ({unit})", ("pressure_msl",), _spreads("pressure_msl")
    ),
}

DEFAULT_PANELS = (
    "temperature",
    "precipitation_probability",
    "precipitation_probability_05mm",
    "precipitation_accumulated",
    "snowfall_accumulated",
    "cloud_cover",
    "wind_speed",
    "wind_gusts",
    "pressure",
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
    since = f" since {stamp(reference)}" if reference is not None else ""
    variable = panel.variables[0]
    consensus = None
    if panel.consensus is not None and len(ensemble.models_for(variable)) > 1:
        consensus = _mid_hour(panel.consensus(ensemble.data[variable]))
    return PanelData(
        title=panel.title.format(unit=unit, since=since),
        unit=unit,
        layers=layers,
        height=panel.height,
        y_axis=panel.y_axis,
        y_floor_zero=panel.floor_zero,
        y_top=_zoom_top(layers, reference) if reference is not None else None,
        reference=reference,
        hover_title=panel.hover_title,
        consensus=consensus,
    )


def _zoom_top(layers: list[Layer], start: pd.Timestamp) -> float | None:
    end = start + pd.Timedelta(hours=PRECIP_SCALE_HOURS)
    highs = [layer.bands[0].high.loc[start:end] for layer in layers if isinstance(layer, Spread)]
    if not highs:
        return None
    top = pd.concat(highs).max()
    # Sums only grow, so the highest band fills the panel exactly at ``end`` and runs off
    # the top afterwards.
    return max(float(top), ZOOM_MIN_TOP) if pd.notna(top) else None


def legend_label(ensemble: Ensemble, model: str, style: ModelStyle) -> str:
    label = f"{style.label} ({ensemble.member_count(model)})"
    run = ensemble.runs.get(model)
    return f"{label} · run {stamp(run)}" if run is not None else label


def consensus_label(ensemble: Ensemble) -> str:
    return f"All members ({sum(ensemble.member_count(model) for model in ensemble.models)})"


def heading(title: str, now: datetime) -> str:
    return f"{title} · generated {stamp(now, MINUTE_STAMP)}"


def footer(ensemble: Ensemble) -> str:
    """Two lines: how to read the chart, then the credit and licence the licences require."""
    return f"{reading_guide(ensemble)}\n{chart_credit(ensemble.models)}"


def image_footer(ensemble: Ensemble) -> list[str]:
    """Footer lines for image files, which cannot link to the licences or carry page notes."""
    return [reading_guide(ensemble), *attribution(ensemble.models), DISCLAIMER]


def reading_guide(ensemble: Ensemble) -> str:
    outer, inner = BANDS
    steps = "grey steps: all members of all models together · " if len(ensemble.models) > 1 else ""
    return (
        f"Lines: ensemble median · dots: values for the hour around them · {steps}"
        f"shading: {band_label(inner)} (darker) and "
        f"{band_label(outer)} of members · (n) = members · grey: night · "
        f"grid point {format_coords(ensemble.latitude, ensemble.longitude)}, "
        f"{ensemble.elevation:.0f} m · times in UTC (Z)"
    )


def band_label(levels: tuple[float, float]) -> str:
    return f"{levels[0]:.0%}–{levels[1]:.0%}"


def format_coords(latitude: float, longitude: float) -> str:
    ns = "N" if latitude >= 0 else "S"
    ew = "E" if longitude >= 0 else "W"
    return f"{abs(latitude):.2f}°{ns} {abs(longitude):.2f}°{ew}"


def data_credit(models: Sequence[str]) -> str:
    return f"{source_credit(models)}; ensemble statistics computed from it"


def chart_credit(models: Sequence[str]) -> str:
    return f"{data_credit(models)} · chart licensed {chart_licence(models)}"


def shows_ecmwf(models: Sequence[str]) -> bool:
    return "ECMWF" in data_sources(models)


def attribution(models: Sequence[str]) -> list[str]:
    """Credit, ECMWF's statement where its data is shown, and where to read the licences."""
    ecmwf = [ECMWF_STATEMENT] if shows_ecmwf(models) else []
    return [chart_credit(models), *ecmwf, licence_texts(models)]


def licence_texts(models: Sequence[str]) -> str:
    """Where to read the licences a chart names, for files that cannot carry links."""
    licences = dict.fromkeys(["CC BY 4.0", chart_licence(models)])
    urls = (LICENCE_URLS[name].removeprefix("https://").rstrip("/") for name in licences)
    return f"Licence texts: {' · '.join(urls)}"
