# Test data

`ensemble_4models.json` is a response of the
[Open-Meteo ensemble API](https://open-meteo.com/en/docs/ensemble-api) for 50.93° N,
7.07° E, recorded on 2026-12-11 13:59 CET with `--save-raw`.

- **Source:** weather data by [Open-Meteo.com](https://open-meteo.com/), based on data
  from Deutscher Wetterdienst, ECMWF and NOAA NCEP.
- **Models:** `dwd_icon_d2_eps_native`, `dwd_icon_d2_eps`, `ecmwf_ifs_europe_ensemble`,
  `gfs_seamless`. No Met Office data is included, so no share-alike terms apply.
- **Licence:** [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Changes:** trimmed to the control run and members 1–3 of each model; the
  `generationtime_ms` field was removed.
- This file is **not** covered by the repository's 0BSD licence.
