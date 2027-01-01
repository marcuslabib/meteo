from meteogram.api import DEFAULT_MODELS
from meteogram.models import PALETTE, assign_styles, chart_licence, data_sources


def test_colour_by_family_and_line_style_and_marker_by_variant_within_family():
    styles = assign_styles(
        [
            "dwd_icon_d2_eps_native",
            "dwd_icon_d2_eps",
            "ecmwf_ifs_europe_ensemble",
            "ncep_gefs_seamless",
        ]
    )
    native, regridded = styles["dwd_icon_d2_eps_native"], styles["dwd_icon_d2_eps"]
    assert native.color == regridded.color == PALETTE[0]
    assert native.linestyle != regridded.linestyle
    assert native.dash != regridded.dash
    assert native.marker != regridded.marker
    assert native.symbol != regridded.symbol
    assert styles["ecmwf_ifs_europe_ensemble"].color == PALETTE[1]
    assert styles["ncep_gefs_seamless"].color == PALETTE[2]


def test_icon_eu_is_a_named_variant_beside_icon_d2():
    styles = assign_styles(["dwd_icon_d2_eps_native", "dwd_icon_eu_eps_native"])
    d2, eu = styles.values()
    assert (d2.label, eu.label) == ("DWD ICON-D2-EPS native", "DWD ICON-EU-EPS native")
    assert d2.color == eu.color == PALETTE[0]
    assert (d2.dash, eu.dash) == ("solid", "dash")
    assert (d2.symbol, eu.symbol) == ("circle", "square")


def test_colour_follows_the_model_not_its_position():
    alone = assign_styles(["ukmo_global_ensemble_20km"])
    mixed = assign_styles(["ecmwf_ifs025_ensemble", "ukmo_global_ensemble_20km"])
    assert alone["ukmo_global_ensemble_20km"] == mixed["ukmo_global_ensemble_20km"]


def test_aifs_and_meteoswiss_are_not_mistaken_for_ifs_and_icon():
    styles = assign_styles(
        ["ecmwf_ifs025_ensemble", "ecmwf_aifs025_ensemble", "icon_eu_eps", "meteoswiss_icon_ch1"]
    )
    colors = [s.color for s in styles.values()]
    assert len(set(colors)) == 4


def test_unknown_models_get_distinct_unused_colours():
    styles = assign_styles(["icon_eu_eps", "mystery_a", "mystery_b"])
    colors = [s.color for s in styles.values()]
    assert len(set(colors)) == 3
    assert styles["mystery_a"].label == "mystery_a"


def test_data_sources_credit_each_provider_once_in_order():
    assert data_sources(
        ["ecmwf_ifs025_ensemble", "gfs_seamless", "ecmwf_aifs025_ensemble", "mystery"]
    ) == ["ECMWF", "NOAA NCEP"]
    assert data_sources(DEFAULT_MODELS) == ["Deutscher Wetterdienst", "ECMWF"]


def test_charts_are_cc_by_unless_they_show_share_alike_met_office_data():
    assert chart_licence(DEFAULT_MODELS) == "CC BY 4.0"
    assert chart_licence(["gfs_seamless", "ecmwf_aifs025_ensemble"]) == "CC BY 4.0"
    assert chart_licence([*DEFAULT_MODELS, "ukmo_global_ensemble_20km"]) == "CC BY-SA 4.0"
