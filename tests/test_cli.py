import json

import pandas as pd
import pytest
import requests

from meteogram import api
from meteogram.cli import main
from meteogram.panels import PANELS

PNG_MAGIC = b"\x89PNG"


def test_plots_saved_response_with_all_panels_and_csv(sample_path, tmp_path, capsys):
    out, csv, html = tmp_path / "m.png", tmp_path / "s.csv", tmp_path / "m.html"
    args = ["--input", str(sample_path), "-o", str(out), "--csv", str(csv), "--html", str(html)]
    assert main(args) == 0
    assert out.read_bytes()[:4] == PNG_MAGIC
    assert "<html" in html.read_text()
    table = pd.read_csv(csv)
    assert table["time"][0] == "2026-12-10T23:00Z"
    assert set(table["model"]) == {
        "dwd_icon_d2_eps_native",
        "dwd_icon_d2_eps",
        "ecmwf_ifs_europe_ensemble",
        "ncep_gefs_seamless",
    }
    printed = capsys.readouterr().out
    assert "wrote" in printed
    assert "when sharing it, credit: Weather data by Open-Meteo.com" in printed
    assert "licensed CC BY 4.0" in printed


def test_save_raw_stores_the_data_credit(sample_path, tmp_path):
    raw = tmp_path / "raw.json"
    assert (
        main(["--input", str(sample_path), "-o", str(tmp_path / "m.png"), "--save-raw", str(raw)])
        == 0
    )
    credit = json.loads(raw.read_text())["credit"]
    assert credit.startswith("Weather data by Open-Meteo.com (CC BY 4.0), based on data from")
    assert "ensemble statistics" not in credit


@pytest.mark.parametrize("panel", list(PANELS))
def test_each_panel_renders_alone(sample_path, tmp_path, panel):
    out = tmp_path / f"{panel}.png"
    assert main(["--input", str(sample_path), "-o", str(out), "--panels", panel]) == 0
    assert out.read_bytes()[:4] == PNG_MAGIC


def test_a_saved_response_with_steps_within_utc_hours_is_a_usage_error(
    sample_path, tmp_path, capsys
):
    saved = json.loads(sample_path.read_text())
    hourly = saved["response"]["hourly"]
    hourly["time"] = [seconds + 1800 for seconds in hourly["time"]]
    half_hour_zone = tmp_path / "delhi.json"
    half_hour_zone.write_text(json.dumps(saved))
    with pytest.raises(SystemExit) as exc:
        main(["--input", str(half_hour_zone)])
    assert exc.value.code == 2
    assert "delhi.json: time steps are not full UTC hours" in capsys.readouterr().err


@pytest.mark.parametrize("content", [None, "no json", "{}"])
def test_an_input_file_that_cannot_be_read_is_a_usage_error(tmp_path, capsys, content):
    path = tmp_path / "raw.json"
    if content is not None:
        path.write_text(content)
    with pytest.raises(SystemExit) as exc:
        main(["--input", str(path)])
    assert exc.value.code == 2
    assert "--input" in capsys.readouterr().err


def test_unknown_panel_is_a_usage_error(sample_path):
    with pytest.raises(SystemExit) as exc:
        main(["--input", str(sample_path), "--panels", "temperature,humidity"])
    assert exc.value.code == 2


@pytest.mark.parametrize(
    "error",
    [api.OpenMeteoError("Cannot initialize model 'nope'"), requests.ConnectionError("offline")],
)
def test_download_failure_is_reported_without_traceback(tmp_path, monkeypatch, capsys, error):
    def fail(*args):
        raise error

    monkeypatch.setattr(api, "fetch_ensemble", fail)
    assert main(["--no-cache", "-o", str(tmp_path / "m.png")]) == 1
    assert capsys.readouterr().err == f"meteogram: error: {error}\n"
    assert not (tmp_path / "m.png").exists()


def test_latitude_without_longitude_is_a_usage_error():
    with pytest.raises(SystemExit) as exc:
        main(["--lat", "50"])
    assert exc.value.code == 2


@pytest.mark.parametrize(
    "value", ["2026-12-12T12:00Z", "2026-12-12 12:00", "2026-12-12T13:00+01:00"]
)
def test_precip_from_accepts_utc_times_with_and_without_offset(sample_path, tmp_path, value):
    out = tmp_path / "m.png"
    args = ["--input", str(sample_path), "-o", str(out), "--precip-from", value]
    assert main(args) == 0
    assert out.read_bytes()[:4] == PNG_MAGIC


@pytest.mark.parametrize("value", ["2026-12-20 12:00", "2026-12-01 12:00"])
def test_precip_from_outside_the_forecast_is_ignored(sample_path, tmp_path, value, capsys):
    out = tmp_path / "m.png"
    args = ["--input", str(sample_path), "-o", str(out), "--precip-from", value]
    assert main(args) == 0
    assert "outside the forecast" in capsys.readouterr().err


@pytest.mark.parametrize(
    "value", ["garbage", "2026-12-12 13:30", "2026-12-01 12:30", "2026-12-12T18:00+05:30"]
)
def test_precip_from_that_is_no_full_utc_hour_is_a_usage_error(sample_path, value):
    with pytest.raises(SystemExit) as exc:
        main(["--input", str(sample_path), "--precip-from", value])
    assert exc.value.code == 2


@pytest.mark.parametrize("value", ["12.12.2026 12:00", "12/12/2026 12:00", "11.12.2026 12:00"])
def test_precip_from_that_is_not_in_iso_form_is_a_usage_error(sample_path, capsys, value):
    with pytest.raises(SystemExit) as exc:
        main(["--input", str(sample_path), "--precip-from", value])
    assert exc.value.code == 2
    assert "--precip-from: not a date and time in ISO form" in capsys.readouterr().err


def test_svg_output_follows_the_file_extension(sample_path, tmp_path):
    out = tmp_path / "m.svg"
    assert main(["--input", str(sample_path), "-o", str(out)]) == 0
    assert "<svg" in out.read_text()[:500]
