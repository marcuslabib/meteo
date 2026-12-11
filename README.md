# meteogram

Ensemble meteograms for a single location, comparing several weather models
side by side. Data comes from the
[Open-Meteo ensemble API](https://open-meteo.com/en/docs/ensemble-api).

Each panel shows, per model, the ensemble median (line) and the 10–90 % member
range (shading), hourly and in local time, with night shaded grey (precipitation
probability is one line per model):

- 2 m temperature
- probability of precipitation ≥ 0.1 mm/h
- accumulated precipitation and snowfall
- cloud cover in oktas (eighths of the sky; Open-Meteo gives percent)
- 10 m wind speed and gusts
- sea-level pressure

Colours mark the model family (DWD ICON, ECMWF, UKMO, …); line style marks
variants within a family. The legend shows each model's member count and, where
Open-Meteo publishes it, the run the data comes from (e.g. `run 11.12. 06Z`).

Output is a PNG (or SVG/PDF, by file extension) and optionally an interactive
HTML page: hover for values, click legend entries to hide models, zoom with the mouse.

## Quick start

```sh
pip install -e ".[dev]"
python -m meteogram                       # 50.93°N 7.07°E, 3 days → out/meteogram.png
python -m meteogram --lat 47.42 --lon 10.98 --name Zugspitze --days 7 \
    --models ecmwf_ifs025_ensemble,icon_seamless_eps,gfs_seamless \
    --csv out/zugspitze.csv --html out/zugspitze.html
```

| Option | Purpose |
| --- | --- |
| `--lat`, `--lon`, `--name` | location (default: 50.93°N 7.07°E, a point on ECMWF's IFS ENS Europe grid); the title shows `--name` or the coordinates |
| `--models a,b,…` | Open-Meteo ensemble model names |
| `--days N` | forecast length in days |
| `--panels …` | subset and order of panels (default: all): `temperature`, `precipitation_probability`, `precipitation_accumulated`, `snowfall_accumulated`, `cloud_cover`, `wind_speed`, `wind_gusts`, `pressure` |
| `--precip-from TIME` | accumulate precipitation and snowfall only from TIME on (`2026-12-12 14:00` in local time, `2026-12-12T12:00Z`, or `now`); the axis is zoomed to the first 12 h after it. A TIME outside the forecast is ignored, as if not given |
| `-o FILE` | image file, format by extension: `.png` (default `out/meteogram.png`), `.svg`, `.pdf` |
| `--html FILE` | also write the interactive HTML page (loads plotly.js from its CDN) |
| `--csv FILE` | also write per-model quantiles (q10…q90) per variable and hour |
| `--save-raw FILE` / `--input FILE` | store a response, or re-plot it offline |
| `--no-cache` | bypass the 1 h HTTP cache in `.cache/` |

## Published site

`python -m meteogram.site` renders every location in [`site.toml`](site.toml) as PNG,
SVG and interactive HTML, plus an `index.html`, into `_site/`. The
[Pages workflow](.github/workflows/pages.yml) does this on every push to `main` and when
started by hand (Actions → Pages → Run workflow), then publishes the result on GitHub
Pages. If any location fails, nothing is published and the previous version stays online.

To add a place, append a `[[location]]` with `lat`, `lon` and optionally `name` to
`site.toml`. `[defaults]` sets `days`, `models`, `panels` and `precip_from` for all
locations; a location can override any of them. `precip_from` works like `--precip-from`:
once the date drops out of the forecast, the charts accumulate from the start again.
`site.toml` is public, so use towns rather than home addresses.

## Development

```sh
pytest
ruff check . && ruff format --check .
```

CI runs these on Python 3.12 with the latest release of each dependency; no other
versions are tested.

## Licence

- **Code:** [0BSD](LICENSE). Use it for anything; no conditions.
- **Weather data, test data and generated charts:** these are not 0BSD.
  - The weather data comes from [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0).
    It is based on data from the providers of the selected models (DWD, ECMWF, NOAA, …).
  - Charts are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  - Exception: a chart that includes a Met Office model (`ukmo_*`) inherits that data's
    [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The defaults and
    the published site use none.
- **Details:** third-party software and services are listed in [NOTICE.md](NOTICE.md).

The charts are not an official weather forecast.
