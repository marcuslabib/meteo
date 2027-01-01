"""Command line entry point: ``python -m meteogram``."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

import requests

from meteogram import api
from meteogram.ensemble import parse
from meteogram.models import chart_licence, source_credit
from meteogram.panels import (
    DEFAULT_PANELS,
    PANELS,
    RenderOptions,
    data_credit,
    format_coords,
    missing_variables,
    required_variables,
    resolve_precip_from,
)
from meteogram.plot import render
from meteogram.stats import summary_table

DEFAULT_LOCATION = (50.93, 7.07)
CSV_TIME = "%Y-%m-%dT%H:%MZ"


def _csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="meteogram",
        description="Plot a multi-model ensemble meteogram for one location (Open-Meteo data).",
    )
    where = parser.add_argument_group("location")
    where.add_argument("--lat", type=float, help=f"latitude (default: {DEFAULT_LOCATION[0]})")
    where.add_argument("--lon", type=float, help=f"longitude (default: {DEFAULT_LOCATION[1]})")
    where.add_argument("--name", help="place name for the title (default: the coordinates)")

    forecast = parser.add_argument_group("forecast")
    forecast.add_argument(
        "--models",
        type=_csv,
        default=list(api.DEFAULT_MODELS),
        help="comma-separated Open-Meteo ensemble models (default: %(default)s)",
    )
    forecast.add_argument("--days", type=int, default=3, help="forecast days (default: 3)")
    forecast.add_argument(
        "--panels",
        type=_csv,
        default=list(DEFAULT_PANELS),
        help=f"comma-separated panels from: {', '.join(PANELS)} "
        f"(default: {', '.join(DEFAULT_PANELS)})",
    )
    forecast.add_argument(
        "--precip-from",
        metavar="TIME",
        help="accumulate precipitation and snowfall only from TIME on: a full hour in UTC in "
        "ISO form, such as '2026-12-12T12:00Z' or '2026-12-12 12:00' (with an offset, as in "
        "'2026-12-12T13:00+01:00', it is converted), or 'now' for the start of the current "
        "hour. The y-axis is zoomed to the 12 h after it. A TIME outside the forecast is "
        "ignored",
    )

    io = parser.add_argument_group("input/output")
    io.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("out/meteogram.png"),
        help="image file; the extension picks the format: .png, .svg, .pdf (default: %(default)s)",
    )
    io.add_argument("--html", type=Path, help="also write an interactive HTML version")
    io.add_argument("--csv", type=Path, help="also write per-model quantiles as CSV")
    io.add_argument("--save-raw", type=Path, help="also write request + raw response as JSON")
    io.add_argument("--input", type=Path, help="plot a file written by --save-raw, no download")
    io.add_argument("--no-cache", action="store_true", help="bypass the 1 h HTTP cache")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    unknown = [key for key in args.panels if key not in PANELS]
    if unknown:
        parser.error(f"unknown panel(s): {', '.join(unknown)}; choose from {', '.join(PANELS)}")

    if (args.lat is None) != (args.lon is None):
        parser.error("--lat and --lon must be given together")
    lat, lon = DEFAULT_LOCATION if args.lat is None else (args.lat, args.lon)

    if args.input:
        try:
            params, payload, runs = api.load_response(args.input)
            lat, lon = params["latitude"], params["longitude"]
            ensemble = parse(payload, _csv(params["hourly"]), _csv(params["models"]))
        except (OSError, ValueError) as exc:
            parser.error(f"--input {args.input}: {exc}")
        ensemble.runs = runs
    else:
        session = api.make_session(cache_dir=None if args.no_cache else Path(".cache"))
        try:
            params, payload, ensemble = api.fetch_ensemble(
                lat, lon, required_variables(args.panels), args.models, args.days, session
            )
        except (api.OpenMeteoError, requests.RequestException, ValueError) as exc:
            print(f"{parser.prog}: error: {exc}", file=sys.stderr)
            return 1

    if args.save_raw:
        api.save_response(
            args.save_raw, params, payload, ensemble.runs, credit=source_credit(ensemble.models)
        )

    missing = missing_variables(ensemble, args.panels)
    if missing:
        parser.error(f"data has no {', '.join(missing)}; pick other --panels")

    try:
        options = RenderOptions(precip_from=resolve_precip_from(args.precip_from, ensemble))
    except ValueError as exc:
        parser.error(f"--precip-from: {exc}")
    if args.precip_from and options.precip_from is None:
        print(
            f"--precip-from {args.precip_from} is outside the forecast; "
            "accumulating from its start",
            file=sys.stderr,
        )

    title = f"Ensemble meteogram · {args.name or format_coords(lat, lon)}"
    render(ensemble, args.output, args.panels, title=title, options=options)
    print(f"wrote {args.output}")
    if args.html:
        from meteogram.html import render_html

        render_html(ensemble, args.html, args.panels, title=title, options=options)
        print(f"wrote {args.html}")
    if args.csv:
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        summary_table(ensemble).to_csv(args.csv, index=False, date_format=CSV_TIME)
        print(f"wrote {args.csv}")
        print(
            f"  when sharing it, credit: {data_credit(ensemble.models)}; "
            f"licensed {chart_licence(ensemble.models)}"
        )
    return 0
