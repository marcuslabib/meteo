"""Display names and line styles for Open-Meteo ensemble models."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

# Fixed categorical order; slots 1-3 stay distinguishable (incl. colour-vision deficiency)
# when every pair can overlap, so the families of the default and published models get them.
PALETTE = (
    "#257de0",  # blue
    "#f47230",  # orange
    "#00b894",  # aqua
    "#f2a600",  # yellow
    "#ee7fac",  # magenta
    "#008a17",  # green
    "#6a4ce2",  # violet
    "#ec4647",  # red
)

LINESTYLES: tuple[str | tuple, ...] = (
    "solid",
    (0, (5, 2)),
    (0, (1, 1.5)),
    (0, (6, 2, 1, 2)),
)
PLOTLY_DASHES = ("solid", "dash", "dot", "dashdot")
MARKERS = ("o", "s", "D", "^")
PLOTLY_SYMBOLS = ("circle", "square", "diamond", "triangle-up")

# Checked in order: AIFS and MeteoSwiss names also contain "ecmwf" / "icon".
_FAMILIES: tuple[tuple[str, tuple[str, ...], int], ...] = (
    ("ecmwf_aifs", ("aifs",), 4),
    ("meteoswiss", ("meteoswiss",), 7),
    ("dwd_icon", ("icon",), 0),
    ("ecmwf_ifs", ("ecmwf", "ifs"), 1),
    ("ncep_gefs", ("gefs", "gfs", "ncep"), 2),
    ("ukmo", ("ukmo",), 3),
    ("cmc_gem", ("gem",), 5),
    ("bom_access", ("bom", "access"), 6),
)

LABELS = {
    "dwd_icon_d2_eps": "DWD ICON-D2-EPS",
    "dwd_icon_d2_eps_native": "DWD ICON-D2-EPS native",
    "dwd_icon_eu_eps": "DWD ICON-EU-EPS",
    "dwd_icon_eu_eps_native": "DWD ICON-EU-EPS native",
    "dwd_icon_global_eps": "DWD ICON-EPS global",
    "dwd_icon_global_eps_native": "DWD ICON-EPS global native",
    "icon_seamless_eps": "DWD ICON-EPS seamless",
    "ecmwf_ifs_europe_ensemble": "ECMWF IFS ENS Europe",
    "ecmwf_ifs025_ensemble": "ECMWF IFS ENS 0.25°",
    "ecmwf_aifs025_ensemble": "ECMWF AIFS ENS 0.25°",
    "ecmwf_aifs_europe_ensemble": "ECMWF AIFS ENS Europe",
    "ukmo_global_ensemble_20km": "UKMO MOGREPS-G 20 km",
    "ncep_gefs_seamless": "NCEP GEFS seamless",
}


# Credit lines for the upstream data behind Open-Meteo (https://open-meteo.com/en/licence).
DATA_SOURCES = {
    "dwd_icon": "Deutscher Wetterdienst",
    "ecmwf_ifs": "ECMWF",
    "ecmwf_aifs": "ECMWF",
    "ukmo": "Met Office (© Crown copyright, CC BY-SA 4.0)",
    "ncep_gefs": "NOAA NCEP",
    "cmc_gem": "Environment and Climate Change Canada",
    "bom_access": "Australian Bureau of Meteorology",
    "meteoswiss": "MeteoSwiss",
}


# Providers whose licence is share-alike (Met Office: CC BY-SA 4.0): charts that show their
# data must be CC BY-SA too. DWD and ECMWF are CC BY 4.0 and NOAA is public domain; the
# remaining providers are unchecked (see NOTICE.md).
SHARE_ALIKE_FAMILIES = frozenset({"ukmo"})

LICENCE_URLS = {
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
}


def chart_licence(models: Sequence[str]) -> str:
    share_alike = any(family(model)[0] in SHARE_ALIKE_FAMILIES for model in models)
    return "CC BY-SA 4.0" if share_alike else "CC BY 4.0"


def source_credit(models: Sequence[str]) -> str:
    """Credit for the weather data of ``models`` as Open-Meteo delivers it."""
    sources = data_sources(models)
    based_on = f", based on data from {', '.join(sources)}" if sources else ""
    return f"Weather data by Open-Meteo.com (CC BY 4.0){based_on}"


def data_sources(models: Sequence[str]) -> list[str]:
    """Upstream data providers to credit for ``models``, in order of first appearance."""
    credits = (DATA_SOURCES.get(family(model)[0]) for model in models)
    return list(dict.fromkeys(credit for credit in credits if credit))


@dataclass(frozen=True)
class ModelStyle:
    label: str
    color: str
    linestyle: str | tuple
    """Matplotlib line style."""
    dash: str
    """The same line style for plotly."""
    marker: str
    """Matplotlib marker where a panel draws dots, which cannot show the line style."""
    symbol: str
    """The same marker for plotly."""


def family(model: str) -> tuple[str, int | None]:
    name = model.lower()
    for family_name, needles, slot in _FAMILIES:
        if any(needle in name for needle in needles):
            return family_name, slot
    return model, None


def assign_styles(models: Sequence[str]) -> dict[str, ModelStyle]:
    """Colour by model family; line style and marker by variant within it (in given order)."""
    families = {model: family(model) for model in models}
    taken = {slot for _, slot in families.values() if slot is not None}
    spare = iter(slot for slot in range(len(PALETTE)) if slot not in taken)
    unknown_slots: dict[str, int] = {}
    variants: dict[str, int] = {}

    styles = {}
    for model in models:
        family_name, slot = families[model]
        if slot is None:
            if family_name not in unknown_slots:
                unknown_slots[family_name] = next(spare, len(PALETTE) - 1)
            slot = unknown_slots[family_name]
        variant = variants.get(family_name, 0)
        variants[family_name] = variant + 1
        styles[model] = ModelStyle(
            label=LABELS.get(model, model),
            color=PALETTE[slot],
            linestyle=LINESTYLES[variant % len(LINESTYLES)],
            dash=PLOTLY_DASHES[variant % len(PLOTLY_DASHES)],
            marker=MARKERS[variant % len(MARKERS)],
            symbol=PLOTLY_SYMBOLS[variant % len(PLOTLY_SYMBOLS)],
        )
    return styles
