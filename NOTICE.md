# Notices

The source code in this repository is licensed under the
[Zero-Clause BSD licence (0BSD)](LICENSE). That grant covers only the code written for
this project. Everything below is third-party material, or covered by its own licence,
and is **not** licensed under 0BSD.

This is an informational summary, not legal advice. The linked licences and terms are
authoritative.

## Weather data and generated charts

- **Source:** all weather data comes from the
  [Open-Meteo ensemble API](https://open-meteo.com/en/docs/ensemble-api). Open-Meteo
  provides it under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) (see
  [Open-Meteo licence](https://open-meteo.com/en/licence)). The free API is used under
  [Open-Meteo's terms](https://open-meteo.com/en/terms): non-commercial, no advertising
  or subscriptions.
- **Upstream providers:** Open-Meteo derives the data from these providers, depending on
  the selected models:

  | Provider | Models used here | Licence |
  | --- | --- | --- |
  | Deutscher Wetterdienst (DWD) | ICON-D2-EPS, ICON-EPS | CC BY 4.0 |
  | European Centre for Medium-Range Weather Forecasts (ECMWF) | IFS ENS, AIFS ENS | CC BY 4.0 and [ECMWF terms](https://apps.ecmwf.int/datasets/licences/general/) |
  | Met Office (© Crown copyright) | MOGREPS-G | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
  | NOAA NCEP | GEFS | public domain ([NWS disclaimer](https://www.weather.gov/disclaimer)) |

  Other models offered by Open-Meteo (for example from Environment Canada, the
  Australian Bureau of Meteorology or MeteoSwiss) have their own terms. Check them on
  the [Open-Meteo licence page](https://open-meteo.com/en/licence) before publishing
  charts of those models.
- **Generated charts:** the PNG, SVG and HTML charts, including the GitHub Pages site,
  are adapted material. They are ensemble statistics computed from the data.
  - They are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  - A chart that includes a Met Office model (`ukmo_*`, CC BY-SA 4.0) is licensed under
    [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) instead, as
    share-alike requires. The published site shows MOGREPS-G, so all its charts are
    CC BY-SA 4.0. The command-line default models use no Met Office data.
  - Every chart carries a credit line naming Open-Meteo, the providers of the models it
    shows, the chart's licence and, in PNG and SVG files, ECMWF's statement (where ECMWF
    data is shown), the addresses of the licence texts and the disclaimer. The same credit is in the files' metadata. The site's
    index page states each chart's licence next to it.
  - The quantile table written by `--csv` is adapted material too: the command prints
    its credit and licence, to be passed on with the file. Files written by
    `--save-raw` hold the unmodified data and store its credit in a `credit` field.
- **ECMWF:** this service is based on data and products of the European Centre for
  Medium-Range Weather Forecasts (ECMWF). Source: [www.ecmwf.int](https://www.ecmwf.int/).
  This ECMWF data is published under a Creative Commons Attribution 4.0 International
  ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)) licence. ECMWF does not
  accept any liability whatsoever for any error or omission in the data, their
  availability, or for any loss or damage arising from their use.
- **Test data:** the test data in `tests/data/` is described in
  [tests/data/README.md](tests/data/README.md) and licensed under CC BY 4.0.

## Software

**Dependencies.** None of them is included in this repository; `pip` installs them
from PyPI, each under its own licence:

| Package | Use | Licence |
| --- | --- | --- |
| [matplotlib](https://matplotlib.org/) | PNG/SVG charts | Matplotlib licence (PSF-based, BSD-compatible) |
| [numpy](https://numpy.org/) | numerics | BSD-3-Clause (bundled parts: 0BSD, MIT, Zlib, CC0-1.0) |
| [pandas](https://pandas.pydata.org/) | data tables | BSD-3-Clause |
| [plotly](https://plotly.com/python/) | HTML charts | MIT |
| [requests](https://requests.readthedocs.io/) | HTTP | Apache-2.0 |
| [requests-cache](https://requests-cache.readthedocs.io/) | HTTP cache | BSD-2-Clause |
| [urllib3](https://urllib3.readthedocs.io/) | HTTP retries | MIT |
| [pytest](https://pytest.org/), [ruff](https://docs.astral.sh/ruff/) | development | MIT |
| [hatchling](https://hatch.pypa.io/) | packaging | MIT |

Their own dependencies come with their own licences, for example certifi (MPL-2.0),
pillow (MIT-CMU) and tzdata (Apache-2.0).

**Docker image.** The image published on ghcr.io (built by the `Dockerfile`) bundles the
code with third-party software, each under its own licence:
- the `python:3.12-slim` base image and the Debian packages `nginx` and
  `libnginx-mod-http-brotli-filter` (both BSD-2-Clause, with libbrotli under MIT): Debian
  packages, with their licences in `/usr/share/doc/*/copyright`, and Python (PSF
  licence, `/usr/local/lib/python3.12/LICENSE.txt`);
- the runtime dependencies above and their own dependencies, installed from PyPI, with
  their licence files in `/usr/local/lib/python3.12/site-packages/*.dist-info/`.

**In generated output:**
- **plotly.js:** the HTML pages load it from `cdn.plot.ly` (MIT, © Plotly, Inc.). The
  repository does not contain it; the Docker image contains a copy only as part of the
  plotly package.
- **Fonts:** chart text is rendered with DejaVu Sans, the font matplotlib ships
  (Bitstream Vera licence; DejaVu changes are public domain).

**Algorithms:** the sun position used for night shading implements the formulas in
NOAA Global Monitoring Laboratory's *General Solar Position Calculations*, a US
government publication. Implementing published formulas does not reuse any
copyrighted code.

## Names and trademarks

The following are names or trademarks of their respective owners:
- DWD, ICON
- ECMWF, IFS, AIFS
- Met Office, MOGREPS
- NOAA, NCEP, GEFS
- Open-Meteo, GitHub, Plotly

They appear here only to identify data sources, models and tools. This project is not
affiliated with or endorsed by any of them.

## No warranty

The charts are **not an official weather forecast**. Use the official warnings of your
national weather service for anything safety-relevant. The software and the charts are
provided as is, without warranty of any kind (see [LICENSE](LICENSE)).
