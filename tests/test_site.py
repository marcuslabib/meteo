from dataclasses import replace
from datetime import UTC, datetime

import pytest

from meteogram import api, favicon, site

CONFIG = """
[defaults]
days = 2
models = ["ecmwf_ifs025_ensemble"]

[[location]]
lat = 50.93
lon = 7.07

[[location]]
name = "St. Moritz"
slug = "moritz"
lat = 46.5
lon = 9.84
days = 5
panels = ["temperature"]
"""


def test_config_applies_defaults_and_names_unnamed_locations_by_coordinates():
    grid, moritz = site.load_config(CONFIG)
    assert (grid.name, grid.slug) == ("50.93°N 7.07°E", "50-93-n-7-07-e")
    assert (grid.days, grid.models) == (2, ("ecmwf_ifs025_ensemble",))
    assert grid.panels == site.DEFAULT_PANELS
    assert (moritz.slug, moritz.days, moritz.panels) == ("moritz", 5, ("temperature",))


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "no \\[\\[location\\]\\]"),
        (
            '[[location]]\nname = "A"\nlat = 1\nlon = 1\npanels = ["humidity"]\n',
            "unknown panel",
        ),
        (
            '[[location]]\nname = "A b"\nlat = 1\nlon = 1\n'
            '[[location]]\nname = "a-b"\nlat = 2\nlon = 2\n',
            "duplicate",
        ),
        ('[[location]]\nname = "Favicon"\nlat = 1\nlon = 1\n', "own files: favicon"),
    ],
)
def test_invalid_configs_are_rejected(text, message):
    with pytest.raises(ValueError, match=message):
        site.load_config(text)


def test_slugify_transliterates_umlauts():
    assert site.slugify("Düsseldorf Süd") == "duesseldorf-sued"


def test_build_writes_pages_and_reports_failed_locations(sample, tmp_path, monkeypatch):
    def fake_fetch(latitude, *args):
        if latitude > 60:
            raise api.OpenMeteoError("no data")
        return {}, {}, sample

    monkeypatch.setattr(api, "fetch_ensemble", fake_fetch)
    monkeypatch.setenv("GITHUB_REPOSITORY", "someone/meteo")
    locations = site.load_config(
        CONFIG.replace('days = 5\npanels = ["temperature"]', "lat = 69.6").replace(
            "lat = 46.5\n", ""
        )
    )
    failures = site.build_site(locations, tmp_path, now=datetime(2026, 12, 11, 12, tzinfo=UTC))

    assert failures == ["St. Moritz: no data"]
    assert {path.name for path in tmp_path.iterdir()} == {
        "index.html",
        "50-93-n-7-07-e.png",
        "50-93-n-7-07-e.svg",
        "50-93-n-7-07-e.html",
        "favicon.ico",
        "favicon.svg",
        "apple-touch-icon.png",
    }
    index = (tmp_path / "index.html").read_text()
    assert "Updated 11.12.2026 12:00Z." in index
    assert favicon.FILE_LINKS in index
    assert favicon.FILE_LINKS in (tmp_path / "50-93-n-7-07-e.html").read_text()
    assert favicon.FILE_LINKS in (tmp_path / "50-93-n-7-07-e.svg").read_text()
    assert 'href="50-93-n-7-07-e.html"' in index
    assert "St. Moritz" not in index
    assert "Open-Meteo.com" in index
    assert "https://github.com/someone/meteo" in index


def test_location_whose_data_lacks_a_panel_variable_fails_alone(sample, tmp_path, monkeypatch):
    del sample.data["wind_gusts_10m"]
    monkeypatch.setattr(api, "fetch_ensemble", lambda *args: ({}, {}, sample))
    gusts = site.Location(name="Gusts", slug="gusts", latitude=0, longitude=0)
    temperature = replace(gusts, name="Temp", slug="temp", panels=("temperature",))
    assert site.build_site([gusts, temperature], tmp_path) == ["Gusts: data has no wind_gusts_10m"]
    assert (tmp_path / "temp.html").exists()
    assert not (tmp_path / "gusts.png").exists()


def test_names_are_escaped_in_the_index():
    location = site.Location(name="<b>X</b>", slug="x", latitude=0, longitude=0)
    page = site.index_html([location], datetime(2026, 12, 11, tzinfo=UTC), None)
    assert "<b>X</b>" not in page
    assert "&lt;b&gt;X&lt;/b&gt;" in page


def test_unreadable_config_is_a_usage_error(tmp_path):
    with pytest.raises(SystemExit) as exc:
        site.main(["--config", str(tmp_path / "missing.toml"), "--out", str(tmp_path)])
    assert exc.value.code == 2


def test_attribution_adds_ecmwf_statement_only_when_ecmwf_data_is_shown():
    with_ecmwf = site.attribution_html(["ecmwf_ifs025_ensemble"])
    assert site.ECMWF_STATEMENT_HTML in with_ecmwf
    assert "by-sa" not in with_ecmwf
    noaa_only = site.attribution_html(["gfs_seamless"])
    assert "NOAA NCEP" in noaa_only
    assert site.ECMWF_STATEMENT_HTML not in noaa_only
    with_met_office = site.attribution_html(["ukmo_global_ensemble_20km"])
    assert '<a href="https://www.metoffice.gov.uk/">Met Office</a>' in with_met_office
    assert "CC BY-SA 4.0</a>)" in with_met_office


def test_index_states_each_charts_own_licence():
    plain = site.Location(name="A", slug="a", latitude=0, longitude=0, models=("gfs_seamless",))
    with_met_office = replace(plain, name="B", slug="b", models=("ukmo_global_ensemble_20km",))
    page = site.index_html([plain, with_met_office], datetime(2026, 12, 11, tzinfo=UTC), None)
    sections = page.split("<section>")[1:]
    by = 'chart licensed <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>'
    by_sa = 'chart licensed <a href="https://creativecommons.org/licenses/by-sa/4.0/">'
    assert by in sections[0]
    assert by_sa in sections[1]
    assert "chart licensed" not in page.split("<footer")[1]


def test_precip_from_in_defaults_applies_to_every_location_and_must_be_a_time():
    text = CONFIG.replace("[defaults]\n", '[defaults]\nprecip_from = "2026-12-12T12:00Z"\n')
    grid, moritz = site.load_config(text)
    assert grid.precip_from == moritz.precip_from == "2026-12-12T12:00Z"
    for no_iso_time in ("soon", "12.12.2026 12:00"):
        text = CONFIG.replace("[defaults]\n", f'[defaults]\nprecip_from = "{no_iso_time}"\n')
        with pytest.raises(ValueError, match="precip_from: not a date and time in ISO form"):
            site.load_config(text)


def test_toml_datetimes_are_accepted_for_precip_from():
    (location,) = site.load_config(
        "[[location]]\nlat = 1\nlon = 2\nprecip_from = 2026-12-12T12:00:00Z\n"
    )
    assert location.precip_from == datetime(2026, 12, 12, 12, tzinfo=UTC)


def test_build_applies_precip_from_and_ignores_it_outside_the_forecast(
    sample, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(api, "fetch_ensemble", lambda *args: ({}, {}, sample))
    inside = site.Location(
        name="In",
        slug="in",
        latitude=0,
        longitude=0,
        panels=("precipitation_accumulated",),
        precip_from="2026-12-12T12:00Z",
    )
    outside = replace(inside, name="Out", slug="out", precip_from="2026-12-01T12:00Z")
    assert site.build_site([inside, outside], tmp_path) == []
    assert "Accumulated precipitation since 12.12. 12Z" in (tmp_path / "in.html").read_text()
    assert "Accumulated precipitation since" not in (tmp_path / "out.html").read_text()
    assert "Out: precip_from 2026-12-01T12:00Z is outside the forecast" in capsys.readouterr().out


def test_build_fails_a_location_whose_precip_from_is_no_full_hour(sample, tmp_path, monkeypatch):
    monkeypatch.setattr(api, "fetch_ensemble", lambda *args: ({}, {}, sample))
    full = site.Location(
        name="Full", slug="full", latitude=0, longitude=0, precip_from="2026-12-12T12:00Z"
    )
    half = replace(full, name="Half", slug="half", precip_from="2026-12-12T12:30Z")
    assert site.build_site([half, full], tmp_path) == [
        "Half: precip_from: not a full hour in UTC: '2026-12-12T12:30Z'"
    ]
    assert (tmp_path / "full.html").exists()
    assert not (tmp_path / "half.html").exists()
