"""Build a static website with meteograms for the locations in a TOML file.

``python -m meteogram.site --config site.toml --out _site``
"""

from __future__ import annotations

import argparse
import html
import os
import re
import sys
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import requests

from meteogram import api, favicon
from meteogram.html import DISCLAIMER_HTML, ECMWF_STATEMENT_HTML, credit_links, render_html
from meteogram.models import chart_licence
from meteogram.panels import (
    DEFAULT_PANELS,
    MINUTE_STAMP,
    PANELS,
    RenderOptions,
    data_credit,
    format_coords,
    missing_variables,
    parse_time,
    required_variables,
    resolve_precip_from,
    shows_ecmwf,
    stamp,
)
from meteogram.plot import render, save_chart

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
OWN_FILES = frozenset({"index", "favicon", "apple-touch-icon"})
"""Names, without suffix, of the files the site writes besides the locations' charts."""


@dataclass(frozen=True)
class Location:
    name: str
    slug: str
    latitude: float
    longitude: float
    days: int = 3
    models: tuple[str, ...] = api.DEFAULT_MODELS
    panels: tuple[str, ...] = DEFAULT_PANELS
    precip_from: str | datetime | None = None
    """Full hour (UTC) to accumulate precipitation from; ignored while outside the forecast."""


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower().translate(_UMLAUTS)).strip("-")


def load_config(text: str) -> list[Location]:
    """``[defaults]`` (days, models, panels, precip_from) apply to every ``[[location]]``.

    A location has lat, lon and optionally name, slug and its own values of the defaults.

    Without a name, a location is titled by its coordinates.
    """
    config = tomllib.loads(text)
    defaults = config.get("defaults", {})
    locations = []
    for entry in config.get("location", []):
        merged = {**defaults, **entry}
        latitude, longitude = float(merged["lat"]), float(merged["lon"])
        name = merged.get("name") or format_coords(latitude, longitude)
        location = Location(
            name=name,
            slug=merged.get("slug") or slugify(name),
            latitude=latitude,
            longitude=longitude,
            days=int(merged.get("days", Location.days)),
            models=tuple(merged.get("models", Location.models)),
            panels=tuple(merged.get("panels", Location.panels)),
            precip_from=merged.get("precip_from"),
        )
        unknown = [panel for panel in location.panels if panel not in PANELS]
        if unknown:
            raise ValueError(f"{location.name}: unknown panel(s) {', '.join(unknown)}")
        if location.precip_from is not None:
            try:
                parse_time(location.precip_from)
            except ValueError as exc:
                raise ValueError(f"{location.name}: precip_from: {exc}") from exc
        locations.append(location)
    slugs = [location.slug for location in locations]
    duplicates = sorted({slug for slug in slugs if slugs.count(slug) > 1})
    if duplicates:
        raise ValueError(f"duplicate location slug(s): {', '.join(duplicates)}")
    taken = sorted(OWN_FILES.intersection(slugs))
    if taken:
        raise ValueError(f"location slug(s) that name the site's own files: {', '.join(taken)}")
    if not locations:
        raise ValueError("no [[location]] entries")
    return locations


def build_site(
    locations: Sequence[Location],
    out: Path,
    session: requests.Session | None = None,
    now: datetime | None = None,
) -> list[str]:
    """Render every location into ``out``; returns one error message per failed location."""
    out.mkdir(parents=True, exist_ok=True)
    now = now or datetime.now(UTC)
    built, failures = [], []
    for location in locations:
        try:
            _, _, ensemble = api.fetch_ensemble(
                location.latitude,
                location.longitude,
                required_variables(location.panels),
                location.models,
                location.days,
                session,
            )
        except (api.OpenMeteoError, requests.RequestException, ValueError) as exc:
            failures.append(f"{location.name}: {exc}")
            continue
        missing = missing_variables(ensemble, location.panels)
        if missing:
            failures.append(f"{location.name}: data has no {', '.join(missing)}")
            continue
        try:
            options = RenderOptions(precip_from=resolve_precip_from(location.precip_from, ensemble))
        except ValueError as exc:
            failures.append(f"{location.name}: precip_from: {exc}")
            continue
        if location.precip_from is not None and options.precip_from is None:
            print(f"{location.name}: precip_from {location.precip_from} is outside the forecast")
        title = f"Ensemble meteogram · {location.name}"
        page = {suffix: out / f"{location.slug}.{suffix}" for suffix in ("png", "svg", "html")}
        figure = render(ensemble, page["png"], location.panels, title=title, options=options)
        save_chart(figure, page["svg"], title, ensemble.models, icon_links=favicon.FILE_LINKS)
        render_html(
            ensemble,
            page["html"],
            location.panels,
            title=title,
            options=options,
            icon_links=favicon.FILE_LINKS,
        )
        built.append(location)
    favicon.write_icons(out)
    (out / "index.html").write_text(index_html(built, now, _repository_url()))
    return failures


def _repository_url() -> str | None:
    repository = os.environ.get("GITHUB_REPOSITORY")
    if not repository:
        return None
    return f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{repository}"


def index_html(locations: Sequence[Location], now: datetime, repository: str | None) -> str:
    sections = "\n".join(
        f"""<section>
  <h2>{html.escape(location.name)}</h2>
  <a href="{location.slug}.html"><img src="{location.slug}.svg"
     alt="Ensemble meteogram for {html.escape(location.name)}" loading="lazy"></a>
  <p><a href="{location.slug}.html">Interactive</a> ·
     <a href="{location.slug}.png">PNG</a> · <a href="{location.slug}.svg">SVG</a> ·
     chart licensed {credit_links(chart_licence(location.models))}</p>
</section>"""
        for location in locations
    )
    source = f' · <a href="{html.escape(repository)}">Source code</a>' if repository else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ensemble meteograms</title>
{favicon.FILE_LINKS}
<style>
  body {{ font-family: system-ui, -apple-system, "Segoe UI", sans-serif; color: #191919;
         max-width: 1200px; margin: 2rem auto; padding: 0 1rem; line-height: 1.5; }}
  img {{ width: 100%; height: auto; border: 1px solid #e7e7e7; }}
  a {{ color: #1757ac; }}
  .note {{ color: #666666; font-size: 0.9rem; }}
</style>
</head>
<body>
<h1>Ensemble meteograms</h1>
<p class="note">Updated {stamp(now, MINUTE_STAMP)}. Lines are ensemble medians, shading
the 10–90 % (darker) and 5–95 % (lighter) ranges of the members. Click a chart for the
interactive version.</p>
{sections}
<footer class="note">
<p>{attribution_html([m for location in locations for m in location.models])}</p>
<p>{DISCLAIMER_HTML}{source}</p>
</footer>
</body>
</html>
"""


def attribution_html(models: Sequence[str]) -> str:
    """Credit for the data behind all charts; each chart's licence is stated with it."""
    text = credit_links(html.escape(data_credit(models), quote=False)) + "."
    if shows_ecmwf(models):
        text += f" {ECMWF_STATEMENT_HTML}"
    return text


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m meteogram.site", description=__doc__.splitlines()[0]
    )
    parser.add_argument("--config", type=Path, default=Path("site.toml"))
    parser.add_argument("--out", type=Path, default=Path("_site"))
    args = parser.parse_args(argv)
    try:
        locations = load_config(args.config.read_text())
    except (OSError, ValueError, KeyError, tomllib.TOMLDecodeError) as exc:
        parser.error(f"{args.config}: {exc}")
    failures = build_site(locations, args.out, api.make_session(cache_dir=None))
    for failure in failures:
        print(failure, file=sys.stderr)
    print(f"built {len(locations) - len(failures)} of {len(locations)} locations in {args.out}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
