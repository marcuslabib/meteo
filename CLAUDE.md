# meteogram

Multi-model ensemble meteograms for a single location, computed from current
[Open-Meteo ensemble API](https://open-meteo.com/en/docs/ensemble-api) data. Goal: a
better alternative to ECMWF's EPSgram (one model, 6-hourly boxes); more analysis and
display options will follow.

## Commands

- Setup: `pip install -e ".[dev]"`
- Tests: `pytest`. They run offline against `tests/data/` and must stay that way: never
  hit the live API from tests.
- Lint and format: `ruff check . && ruff format --check .`. CI runs both, plus pytest.
- Run: `python -m meteogram` writes `out/meteogram.png` for 50.93°N 7.07°E (a point on
  the ECMWF IFS ENS Europe grid) with the default
  models over 3 days. Options: `--lat/--lon/--name`, `--models a,b`, `--days N`,
  `--panels ...`, `--precip-from TIME`, `-o FILE` (.png/.svg/.pdf), `--html FILE`,
  `--csv FILE`, `--save-raw FILE`, `--input FILE`.
- Re-plot offline: `python -m meteogram --input tests/data/ensemble_4models.json`
- Site: `python -m meteogram.site --config site.toml --out _site` renders every
  `[[location]]` (PNG, SVG, HTML) plus `index.html` and the icon files. It exits 1 if any
  location fails, so `.github/workflows/pages.yml` does not deploy a partial site.
- Docker: `docker compose up --build -d` serves the site for `./site.toml` on
  http://localhost:8000. The image (`Dockerfile`, `docker/start.sh`) builds the site once
  at container start, from `$SITE_TOML` if set, else `/app/site.toml`, then serves it
  with nginx (`docker/nginx.conf`: gzip and brotli; Debian 13 has no nginx zstd module),
  also when some locations failed; a restart refreshes it. With `QUIT_AFTER_SECONDS` set
  (24 hours in `compose.yaml`, unset in `compose.ghcr.yaml`; owner's decision, 2027-01),
  a timer in `start.sh` sends nginx SIGQUIT after that time and the restart policy starts
  the container again; nginx must stay the main process, so no wrapper such as `timeout`.
  The `Dockerfile` installs only the dependencies, read from `pyproject.toml`, before it
  copies the source, so that a source change reuses that layer (which keeps its
  dependency versions until `pyproject.toml` or the base image changes). The package
  itself is not installed: it runs from `/app` (`PYTHONPATH`), and the image has no
  `meteogram` command. It runs unprivileged and must write only to `/tmp`, so that it
  keeps working with a read-only root filesystem, no capabilities and `no-new-privileges`
  (both compose files and the CI smoke test use all three). `compose.ghcr.yaml` runs the
  published `ghcr.io/marcuslabib/meteo` image with the config inline in `SITE_TOML`
  (Compose cannot mount an inline file into a read-only container) and needs no clone.
  `.github/workflows/image.yml` smoke-tests the image (live API), including gzip and
  brotli negotiation and the quit after `QUIT_AFTER_SECONDS`, and pushes it from `main`
  for amd64 and arm64.

Live runs need network access to `ensemble-api.open-meteo.com`. HTTP responses are cached
for 1 h in `.cache/`; `--no-cache` bypasses it.

## Layout

- `meteogram/api.py`: request parameters, HTTP session (retries, cache), model run
  times, and save/load of raw responses as `{"request", "response", "runs"}`.
- `meteogram/ensemble.py`: response → `Ensemble`. Per variable it holds a DataFrame
  indexed by time (UTC), with MultiIndex columns `(model, member)`.
- `meteogram/stats.py`: quantiles, exceedance probability, accumulation, CSV summary.
  Quantiles use Weibull plotting positions (k-th of n members = k/(n+1)), so that a
  p–q band of a calibrated ensemble holds the observation with probability q − p.
- `meteogram/models.py`: model labels, colour per model family, line style and marker per
  variant.
- `meteogram/panels.py`: `PANELS` registry. Each panel builds renderer-neutral layers
  (`Spread` = median + one band per `BANDS` range, `Dots` = one value per hour) plus
  title, unit, y-axis hints and the all-members consensus as `PanelData`; also legend,
  heading and footer texts.
- `meteogram/plot.py`: PNG/SVG/PDF renderer (matplotlib). `meteogram/html.py`: interactive
  HTML renderer (plotly). Both draw the same `PanelData`; keep them in step.
- `meteogram/solar.py`: sun elevation and night intervals for the night shading.
- `meteogram/theme.py`: colours shared by both renderers.
- `meteogram/favicon.py`: the pages' icon, one geometry as SVG, PNG and ICO.
- `meteogram/cli.py`: argparse entry point.
- `meteogram/site.py`: static site for the locations in `site.toml` (GitHub Pages).

## Open-Meteo ensemble API facts (checked against the live API, 2026-12)

- Hourly keys are `{variable}[_memberNN][_{model}]`. The un-numbered key is the
  control run; we store it as member 0.
- With a single model requested there is **no** model suffix.
- The suffix can differ from the requested name (`gfs_seamless` comes back as
  `ncep_gefs_seamless`), so always take model names from the response.
- Values beyond a model's horizon are `null`, which becomes NaN. Horizons: ICON-D2-EPS
  ≈ 2 days, ICON-EU-EPS 5 days, ICON-EPS seamless ≈ 7.5 days, UKMO / ECMWF / GEFS ≥ 10
  days, except the 6z run of ECMWF IFS ENS Europe, which ends after 144 h (checked
  2027-01-01). That model also has no values before its run time.
- DWD ICON ensembles (docs and live API, 2027-01-01): `dwd_icon_d2_eps_native` (2 km, a
  run every 3 h), `dwd_icon_eu_eps_native` (6.5 km, 120 h, every 6 h) and
  `dwd_icon_global_eps_native` (13 km, 180 h, every 12 h, no wind gusts). The names without
  `_native` return the same values. ICON-EU and global are hourly only up to 48 h, then
  3-hourly up to 72 h, then 6-hourly (global: 12-hourly after 120 h). Like GEFS totals,
  each precipitation total then comes back as equal hourly values, and gusts as one
  value per block, repeated (presumably its maximum, as DWD defines gusts; not checked).
  `icon_seamless_eps` never contains ICON-D2: it is ICON-EU member for member until 3 h
  before ICON-EU ends, blends into the global ensemble over those 3 h, and has no gusts
  after them. ICON-D2-EPS takes its boundary values from ICON-EU-EPS, so the two are not
  independent.
- We request `timeformat=unixtime` and `timezone=GMT` (`UTC` is accepted too and comes
  back as `GMT`): the steps are full UTC hours. With `timezone=auto` the days start at
  local midnight and the steps are full local hours, which are half UTC hours in zones
  such as Asia/Kolkata (first step 18:30Z at 28.6°N 77.2°E; checked 2027-01-01). `parse`
  rejects such a response, so a `--save-raw` file that an older version made for such a
  zone cannot be plotted any more: `--input` reports it as a usage error, like any file
  it cannot read. Older files for zones with full-hour offsets still plot.
- `start_hour` and `end_hour` (`2027-01-01T19:00`, in the request's time zone, both
  included) choose the hours freely, at the same call cost; `forecast_days` must then be
  left out ("mutually exclusive"). Hours before now are served too: GEFS, MOGREPS-G,
  ICON-D2 and IFS 0.25° had values back to the day before, IFS ENS Europe only from its
  current run on (checked 2027-01-01). `forecast_days=N` alone gives N days from 00:00 of
  the current day in the request's time zone.
- `precipitation` at time t is the sum over the hour *ending* at t. GEFS is 3-hourly, and
  each 3 h total comes back as three equal hourly values (visible in `tests/data/`; checked
  again 2027-01-01).
- Errors come back as HTTP 400 with `{"error": true, "reason": "..."}`.
- ECMWF ensembles: `ecmwf_ifs_europe_ensemble` (native O1280 grid, about 9 km, hourly up
  to 90 h, 0z and 6z runs only; 50.93°N 7.07°E is one of its grid points),
  `ecmwf_ifs025_ensemble`, `ecmwf_aifs025_ensemble` and `ecmwf_aifs_europe_ensemble`
  (31 km, 6-hourly). There is no "central Europe" ECMWF ensemble. MeteoSwiss ICON-CH1/CH2
  have no data at 50.93°N 7.07°E.
- Members including control: ICON-D2-EPS 20, ICON-EPS 40, ECMWF IFS/AIFS ENS 51,
  UKMO MOGREPS-G 18, GEFS 31. Open-Meteo serves one MOGREPS-G run per request, not the
  Met Office's time-lagged 36 members; it has all 7 variables including gusts, hourly
  (checked 2026-12-18 at 50.86°N 6.90°E).
- The data is licensed CC BY 4.0, except Met Office data (`ukmo_*`, CC BY-SA 4.0): keep
  the Open-Meteo attribution in every figure.
- Call cost: the free tier allows 10 000 calls/day, and one ensemble request counts as
  about (variables × total members) / 10 calls (see the `X-RateLimit-Cost` response
  header). The default request (7 variables, 71 members) costs ≈ 50.
- The API sends `access-control-allow-origin: *`, so browser pages can call it directly.
- Run times come from `/data/{domain}/static/meta.json`, and domain names do not always
  match API model names: `dwd_icon_d2_eps` is served from `dwd_icon_d2_eps_native` (the
  same-named domain stopped updating in 2026-10), and `ecmwf_ifs_europe_ensemble` has
  metadata only under `ecmwf_ifs_europe_ensemble_mean`. The mapping is `RUN_DOMAINS`
  in `api.py`; stale metadata is ignored, and seamless blends get no run time. Since
  2027-01 the un-suffixed ICON domains answer with a redirect to their `_native` one.
- `dwd_icon_d2_eps` (regridded) returns exactly the same values as `dwd_icon_d2_eps_native`
  (checked 2026-12-11 at two points), so defaults and `site.toml` request only the native
  one; requesting both only doubles the ICON-D2 cost.
- `tests/data/ensemble_4models.json` is a real `--save-raw` response for 50.93°N 7.07°E
  from 2026-12-11 13:59 CET (ICON-D2 native + regridded, ECMWF IFS ENS Europe, GEFS
  seamless, which comes back as `ncep_gefs_seamless` without a run time) with all 7
  variables, trimmed to the control plus members 1–3. All
  72 h are kept, so ICON-D2's trailing nulls are included. It was requested with
  `timezone=auto`, so it starts at 23Z (local midnight); a request made now starts at 00Z.

## Conventions

- New panel: add a `Panel` to `PANELS` in `panels.py`, listing the variables it needs.
  The CLI requests the union of variables over the selected panels. Both renderers
  handle `Spread`/`Dots`; a new layer type needs code in both.
- Times: every time shown or written is UTC and ends in Z (owner's decision, 2027-01:
  "consequently UTC", in the short form of the run label). A full hour is `01.01. 06Z`
  (`HOUR_STAMP` in `panels.py`: model runs, start of the accumulation), on the axes `06Z`
  with the weekday and date below, in the HTML hover `Fri 01.01. 06Z`. Only the time a
  chart or the index page was made has minutes, and the year: `01.01.2027 16:52Z`
  (`MINUTE_STAMP`). Format times with `stamp()`, which converts to UTC first. The
  location's time zone is not known and not used: the night shading comes from the sun's
  elevation. Input follows the display: `--precip-from` and `precip_from` without an
  offset are UTC. `--csv` writes `time` as `2026-12-12T12:00Z`.
- No date is month first, anywhere (owner's decision, 2027-01: "i definitely do not want
  any month first anywhere"). Shown dates are day first (`01.01.`), written ones ISO 8601.
  Text input is read only in ISO 8601 form, with `datetime.fromisoformat` (`parse_time` in
  `panels.py`): pandas reads `02.01.2027 09:00` as 1 February and `13.01.2027` as
  13 January, so never hand it a date a person typed.
- Where a chart starts (owner's decision, 2027-01: UTC times do not mean a start at 00Z;
  "the astronomical time in the middle of a shaded night zone (approximately)"): at the
  last full UTC hour nearest to mean solar midnight at the location's longitude
  (`midnight_hour` in `solar.py`, `window_start` in `api.py`), for `days` × 24 h. Mean
  solar time, not the true one, so that the hour does not change during the year. It is
  00Z between 7.5°W and 7.5°E, so for both locations in `site.toml`, 19Z in Delhi and
  05Z in New York. The daily Pages build runs just after it (00:17 UTC), so that it shows
  three days ahead. The image axis puts dates at 00Z and also names the day a chart
  starts in, at its left edge, unless the next date is too close (`DATE_LABEL_SPAN`). A
  date that close to the right edge gets its tick without a label, which would stick
  out of the chart (a start at 01Z to 05Z on a 3-day chart).
- Where a value sits in time (Open-Meteo's "valid time", docs read 2026-12-21; display is
  the owner's decision): temperature, cloud cover, wind speed and pressure are
  instantaneous and drawn at their time stamp. A value that covers the hour ending at its
  stamp is drawn as a dot at the middle of that hour (11:30 for the 12:00 value), without
  connecting lines, and the HTML hover names the hour (`11–12Z`, under a heading with
  the date only): the precipitation probabilities
  (`Dots`) and the wind gusts, which are the hour's maximum (`Spread` with `mid_hour`:
  median dots over the bands). Accumulations are sums up to the stamp, and the HTML hover
  says "Accumulated until …" (`hover_title`). A new panel for a preceding-hour variable
  follows the same rule.
- Precipitation probability: one panel per limit (owner's decision, 2027-01: a further
  panel, not both limits in one). 0.1 mm/h is any measurable precipitation, the limit of
  Open-Meteo's own `precipitation_probability` (docs read 2027-01-01); 0.5 mm/h
  (`precipitation_probability_05mm`) sits directly below it. Both come from
  `_precipitation_probability(threshold_mm)` in `panels.py`, are in `DEFAULT_PANELS` and
  need only `precipitation`, so the second costs no API calls. At 0.5 mm/h the 3-hourly
  models read low: a GEFS member reaches it only with 1.5 mm in 3 h.
- Consensus (owner's decision, 2026-12): the probability panels and the gust panel also
  draw a grey step over each hour, computed over the members of all models together
  (`Panel.consensus`, `PanelData.consensus`). Every member weighs the same on purpose, so
  ECMWF's 51 members count for more than ICON-D2's 20; it is a pooled raw ensemble, not a
  calibrated blend. The pool shrinks where a model's horizon ends, and requesting the same
  model twice (ICON-D2 native and regridded, as in `tests/data/`) counts it twice. Not
  drawn for a single model.
- `--precip-from` (and `precip_from` in `site.toml`): a time outside the forecast is
  treated as not given (`resolve_precip_from` in `panels.py`), so a fixed date in the site
  config expires instead of breaking later site builds. Values that are not in ISO 8601
  form are errors, and so is a time that is not a full hour in UTC, also outside the
  forecast (owner's decision, 2026-12): sums are hourly and cannot start within an hour.
  So a full local hour in a half-hour zone (`18:00+05:30`) is an error. `now` is the one
  exception and means the start of the current hour. Inside the forecast, the
  accumulated-precipitation panel restarts each
  member's sum at 0 at that hour, so the first value that can be above 0 is one hour later
  and is that hour's precipitation; it leaves earlier hours empty, and sets the y-axis top
  to the highest 5–95 % band value within `PRECIP_SCALE_HOURS` (12 h) after it. Later
  values run off the top on purpose, to zoom in on that window.
- Colours are fixed per model family in `models.py`, never assigned by position.
  Only the first three palette slots stay distinguishable (including for colour-vision
  deficiency) when every pair can overlap, so they go to the families used by default
  and on the site (DWD ICON, ECMWF IFS, NCEP GEFS); beyond that, line style and the
  legend carry identity. UKMO, also on the site, has slot 4 (amber), which comes close
  to ECMWF IFS orange for deuteranopia.
- After changing a plot, render it (use `--input` with the fixture when offline) and
  look at the PNG before calling the change done. For HTML, screenshot it with headless
  Chrome (`--headless=new --screenshot=… --virtual-time-budget=8000 file://…`); the page
  needs `cdn.plot.ly`.
- Icon (`favicon.py`, the owner's idea, 2027-01): a cloud of dots in the first three
  palette colours, as a reminder of an ensemble, with three blue streaks of rain below.
  Dots this small blur at tab size in any case, so the icon blurs them itself (`BLUR`,
  about one pixel of a 16 px rendering) and then raises the opacity (`OPACITY_GAIN`),
  which keeps it visible on dark tab bars; that way every size looks alike. The dots are
  the letters of `_CLOUD`. `png()` must stay in step with the SVG's filter: it blurs
  sRGB values after drawing the pixels, as browsers do. Site pages link the three files
  next to them (`FILE_LINKS`), because the Pages site is not at the root of its host; a
  `--html` page embeds the SVG (`INLINE_LINK`) to stay one file. The links are closed
  (`/>`), because a chart SVG carries them too and is XML.
  A chart image that a browser shows on its own has no page around it to name the icon.
  An SVG therefore gets the links itself, in an XHTML `head` directly below its root
  (`_with_icon` in `plot.py`): the file links on the site, the embedded one from `-o`.
  A PNG cannot name an icon, and the browser asks for `/favicon.ico` at the root of the
  host, which only finds the icon where the site is at the root (Docker):
  `marcuslabib.github.io/favicon.ico` is a 404.
  Checked 2027-01-02 in Chromium 159, which takes `favicon.svg`, since the `.ico` link
  has a size, and in WebKitGTK 2.52, the engine Safari uses: it finds the links only in
  such a `head`, and takes no icon from a `data:` address, so the embedded icon of a
  `--html` page or a `-o` SVG shows in Chromium only. Safari itself and Firefox were not
  tested. Safari shows SVG icons from 26.0 on and uses the `.ico` before; whether it
  applies the filter was not tested.
- plotly.js has no time zones: the HTML renderer passes UTC times with the zone dropped
  (`_wall`).
- HTML hover: plotly's unified hover lists each trace's nearest point up to 20 px from the
  hovered time, so a model that has ended, or not yet started, would stay in the box with
  a value from another hour (about 3 h away on a desktop 7-day chart, 10 h at phone
  width). The model traces therefore carry a one-hour `xperiod` centred on each point
  (`_own_hour` in `html.py`), and plotly lists such a point only while the hovered time is
  inside its period. The consensus trace needs none: it has a value wherever any model
  has. Checked in Chromium with the installed package's plotly.js, 2027-01-01.
- Tested versions: only what CI installs, i.e. Python 3.12 and the latest release of each
  dependency. Older versions are not tested, and keeping them working is not a goal.
- Licensing: code is 0BSD (`LICENSE`). Weather data, `tests/data/` and generated charts
  are CC BY 4.0, except where Met Office data makes them CC BY-SA 4.0; see `NOTICE.md`.
  - Met Office data (`ukmo_*`) is CC BY-SA 4.0, and `chart_licence()` then marks the
    chart CC BY-SA. `site.toml` shows MOGREPS-G on purpose (owner's decision, 2026-12),
    so the site's charts are CC BY-SA 4.0. Keep Met Office models out of
    `DEFAULT_MODELS` and `tests/data/`.
  - Never drop or shorten the data credit: chart footers, HTML links, the site footer,
    and the ECMWF statement on every HTML page (index and chart pages) and image that
    shows ECMWF data. HTML pages and images also carry the "not an official forecast"
    disclaimer.
  - ECMWF's terms (https://apps.ecmwf.int/datasets/licences/general/, read 2026-12-18)
    require on services built with its data: the "based on data and products of …
    (ECMWF)" statement, "Source www.ecmwf.int", the CC BY 4.0 licence statement with
    its link, the liability disclaimer, and an indication of changes. `ECMWF_STATEMENT`
    in `panels.py` has the first four (HTML adds links: `ECMWF_STATEMENT_HTML`); the
    credit line's "ensemble statistics computed from it" is the last. They add no
    restriction that conflicts with CC BY-SA.
  - Files cannot carry links, so PNG/SVG footers (`image_footer`) add the ECMWF
    statement, the licence texts' addresses and the disclaimer, and `save_chart` writes
    the same into PNG, SVG and PDF metadata. The figure grows with the footer's lines,
    so the panels keep their height. The index page states each chart's own
    licence, since locations can override `models`. `--csv` prints the credit, and
    `--save-raw` stores it in the JSON.
  - Before supporting a model from a new provider, add its credit to `DATA_SOURCES` in
    `models.py` and check its licence on https://open-meteo.com/en/licence.
  - Never vendor third-party code or bundle plotly.js (`include_plotlyjs="cdn"`) without
    updating `NOTICE.md`. The Docker image does redistribute the base image and the
    dependencies; `NOTICE.md` lists where their licences are inside it.
- Comments: default to none. A comment must say something the code, names, and the
  callee's docs don't: a non-obvious *why*, an invariant, a unit, or a surprising
  behaviour. Never write comments that justify a change to a reviewer; that belongs in
  the commit message or PR description.
