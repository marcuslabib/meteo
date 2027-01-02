# meteogram

Ensemble meteograms for a single location, comparing several weather models
side by side. Data comes from the
[Open-Meteo ensemble API](https://open-meteo.com/en/docs/ensemble-api).

Each panel shows, per model, the ensemble median (line) and the 10–90 % and 5–95 %
member ranges (darker and lighter shading), hourly, with the location's night shaded
grey. Values that cover an hour instead of a moment are dots at the middle of that hour:
the precipitation probabilities (one dot per model, no ranges) and the wind gusts (the
hour's maximum; median dots over the ranges). With several models, these panels also
get a grey step line computed over the members of all models together, each member
weighing the same, so a model with more members counts for more. Accumulated values are
sums up to their time:

- 2 m temperature
- probability of precipitation ≥ 0.1 mm/h (any measurable precipitation) and, in a panel
  of its own, ≥ 0.5 mm/h (rain you would notice): the share of members with at least that
  much in the hour. Models with 3-hourly data (GEFS) come with each total spread evenly
  over its three hours, so they reach 0.5 mm/h only from 1.5 mm in 3 h on and miss
  shorter showers. Other models get coarser further out (ICON-EU-EPS: 3-hourly after
  48 h, 6-hourly after 72 h), which shows as runs of equal dots
- accumulated precipitation and snowfall
- cloud cover in oktas (eighths of the sky; Open-Meteo gives percent)
- 10 m wind speed and gusts
- sea-level pressure

Colours mark the model family (DWD ICON, ECMWF, UKMO, …); line style and dot shape
mark variants within a family. The legend shows each model's member count and, where
Open-Meteo publishes it, the run the data comes from (e.g. `run 11.12. 06Z`).

A model is drawn as far as its data goes, and the grey line then continues with the
members that are left. ICON-D2-EPS (2 km) covers two days and ICON-EU-EPS (6.5 km) five:
`--models dwd_icon_d2_eps_native,dwd_icon_eu_eps_native,…` shows both in ICON's colour,
the first with a solid line and round dots, the second dashed with square dots.
`icon_seamless_eps` is no substitute for the pair: it is ICON-EU-EPS followed by the
global ICON-EPS, without ICON-D2.

All times are UTC and end in Z, wherever the location is: the hours on the axis (`06Z`)
and in the interactive page (`Fri 11.12. 06Z`, `05–06Z` for a value that covers an hour),
the model runs and the start of the accumulation (`11.12. 06Z`), and the time the chart
was made, to the minute (`generated 11.12.2026 12:59Z`).

A chart starts in the middle of the night at its location: at the last full UTC hour
nearest to solar midnight there, which is 00Z between 7.5°W and 7.5°E, 19Z in Delhi and
05Z in New York. From there it covers `--days` times 24 hours.

Output is a PNG (or SVG/PDF, by file extension) and optionally an interactive
HTML page: hover for values, click legend entries to hide models, zoom with the mouse.
HTML pages and SVG charts have an icon for the browser tab: a cloud of blurred dots in
the colours of the default model families, with rain below.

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
| `--days N` | length in days, counted from the last solar midnight at the location |
| `--panels …` | subset and order of panels (default: all): `temperature`, `precipitation_probability` (≥ 0.1 mm/h), `precipitation_probability_05mm` (≥ 0.5 mm/h), `precipitation_accumulated`, `snowfall_accumulated`, `cloud_cover`, `wind_speed`, `wind_gusts`, `pressure` |
| `--precip-from TIME` | accumulate precipitation and snowfall only from TIME on. TIME must be a full hour in UTC, written in ISO 8601 form, year first (`2026-12-12T12:00Z`, the same as `2026-12-12 12:00`; a time with another offset, such as `2026-12-12T13:00+01:00`, is converted), or `now` for the start of the current hour. Any other form, such as `12.12.2026 12:00`, is an error, so that no date is read month first. The sum is 0 at TIME; one hour later it is that hour's precipitation. The axis is zoomed to the first 12 h after it. A TIME outside the forecast is ignored, as if not given |
| `-o FILE` | image file, format by extension: `.png` (default `out/meteogram.png`), `.svg`, `.pdf` |
| `--html FILE` | also write the interactive HTML page (loads plotly.js from its CDN) |
| `--csv FILE` | also write per-model quantiles (q05…q95) per variable and hour (`time` is UTC, as `2026-12-12T12:00Z`); prints the credit and licence to pass on with the file |
| `--save-raw FILE` / `--input FILE` | store a response with its data credit, or re-plot it offline. A file that an older version saved for a time zone with a half-hour offset (such as India) has steps within UTC hours and cannot be plotted; fetch the data again |
| `--no-cache` | bypass the 1 h HTTP cache in `.cache/` |

## Published site

`python -m meteogram.site` renders every location in [`site.toml`](site.toml) as PNG,
SVG and interactive HTML, plus an `index.html` and the pages' icon (`favicon.ico`,
`favicon.svg`, `apple-touch-icon.png`), into `_site/`. The
[Pages workflow](.github/workflows/pages.yml) does this on every push to `main` and when
started by hand (Actions → Pages → Run workflow), then publishes the result on GitHub
Pages. If any location fails, nothing is published and the previous version stays online.

To add a place, append a `[[location]]` with `lat`, `lon` and optionally `name` to
`site.toml`. `[defaults]` sets `days`, `models`, `panels` and `precip_from` for all
locations; a location can override any of them. `precip_from` works like `--precip-from`:
it must be a full hour in UTC in ISO 8601 form (otherwise the location fails), and once
the date drops out of the forecast, the charts accumulate from the start again.
`site.toml` is public, so use towns rather than home addresses.

## Docker

The image `ghcr.io/marcuslabib/meteo` contains the code and its dependencies, no charts.
When a container starts, it renders every location in its config and serves the site
(index page, PNG, SVG and interactive HTML) on port 8000. The charts do not update while
it runs: restart the container for a new forecast. With `QUIT_AFTER_SECONDS` set, the
container quits by itself after that many seconds, so that a restart policy such as
`unless-stopped` starts it again with a new forecast. With the models of this
repository's `site.toml`, each start costs about 84 of the 10 000 free daily Open-Meteo
calls per location, and the charts are CC BY-SA 4.0 because they include Met Office data
(see [Licence](#licence)).

- **Without a clone:** save [`compose.ghcr.yaml`](compose.ghcr.yaml) as `compose.yaml`
  in an empty folder, put your locations into its `SITE_TOML` variable, and run
  `docker compose up -d`. The charts are on http://localhost:8000.
- **From a clone:** `docker compose up --build -d` builds the image from the source and
  uses `./site.toml` (see [`compose.yaml`](compose.yaml)). It sets `QUIT_AFTER_SECONDS`
  to 24 hours. A rebuild reuses the layer with the dependencies as long as
  `pyproject.toml` is unchanged; `docker compose build --pull --no-cache` updates them
  and the base image.
- **Plain Docker:**
  ```sh
  docker run -p 127.0.0.1:8000:8000 -v "$PWD/my.toml:/app/site.toml:ro" \
      --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges \
      ghcr.io/marcuslabib/meteo
  ```

The config is `/app/site.toml` (a copy of this repository's), replaced by the contents of
the `SITE_TOML` environment variable if that is set. If the config is invalid, the
container exits with an error; if only some locations fail, it serves the others.

The image runs on any Docker host, on x86-64 and ARM64 (e.g. a Raspberry Pi or a Mac).
nginx serves the site over plain HTTP and compresses HTML and SVG with brotli or gzip,
whichever the client prefers. Browsers offer brotli only over HTTPS, so they get it once a
TLS proxy is in front. The container runs as an unprivileged user and writes only to
`/tmp`, so it works with a read-only root filesystem, no Linux capabilities and
`no-new-privileges`: both compose files and the `docker run` line above set all three.
The compose files publish the port on `127.0.0.1` only; to reach the charts from other
machines, drop `127.0.0.1:` from `ports`. On the internet, put a reverse proxy with HTTPS
in front of it.

The [Image workflow](.github/workflows/image.yml) builds the image on every push to
`main`, checks that a container serves the site, and pushes it to ghcr.io as `latest` and
`sha-<commit>`. Pull requests build and check it without pushing. A new package on
ghcr.io can start out private: to let others pull it without logging in, make it public
in the package's settings.

## Development

```sh
pytest
ruff check . && ruff format --check .
```

CI runs these on Python 3.12 with the latest release of each dependency; no other
versions are tested.

## Licence

- **Code:** [0BSD](LICENSE). Use it for anything; no conditions. That includes the
  pages' icon, which the code draws.
- **Weather data, test data and generated charts:** these are not 0BSD.
  - The weather data comes from [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0).
    It is based on data from the providers of the selected models (DWD, ECMWF, NOAA,
    the Met Office, …).
  - Charts are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  - Exception: a chart that includes a Met Office model (`ukmo_*`) inherits that data's
    [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The published site
    shows MOGREPS-G, so its charts are CC BY-SA 4.0; the command-line defaults use no
    Met Office model.
  - Each chart states its credit and licence in its footer, with the addresses of the
    licence texts, and in its file metadata. The site also states each chart's licence
    next to it.
- **Docker image:** besides the code, it contains Debian, Python and the dependencies,
  each under its own licence.
- **Details:** third-party software and services are listed in [NOTICE.md](NOTICE.md).

The charts are not an official weather forecast.
