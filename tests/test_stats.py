import math

import numpy as np
import pandas as pd

from meteogram.stats import accumulate, exceedance_probability, quantiles, summary_table

NAN = np.nan


def frame(rows):
    return pd.DataFrame(rows, index=pd.date_range("2026-12-11", periods=len(rows), freq="h"))


def test_quantiles_ignore_missing_members_and_keep_empty_rows_nan():
    q = quantiles(frame([[1, 2, 3, 4, 5], [10, NAN, 30, NAN, 20], [NAN] * 5]), (0.1, 0.5, 0.9))
    assert q.columns.tolist() == [0.1, 0.5, 0.9]
    assert q[0.5].iloc[0] == 3
    assert q[0.5].iloc[1] == 20
    assert q.iloc[2].isna().all()


def test_quantiles_place_the_kth_of_n_members_at_k_over_n_plus_1():
    members = frame([list(range(1, 20))])
    q = quantiles(members, (0.025, 0.05, 0.1, 0.5, 0.9, 0.95, 0.975))
    assert q.iloc[0].tolist() == [1, 1, 2, 10, 18, 19, 19]


def test_exceedance_probability_counts_only_members_with_data():
    p = exceedance_probability(frame([[0.0, 0.2, NAN, 0.1], [NAN] * 4]), 0.1)
    assert p.iloc[0] == 2 / 3
    assert math.isnan(p.iloc[1])


def test_accumulate_keeps_gaps():
    acc = accumulate(frame([[1.0], [NAN], [2.0]]))
    assert acc[0].iloc[0] == 1.0
    assert math.isnan(acc[0].iloc[1])
    assert acc[0].iloc[2] == 3.0


def test_accumulate_from_start_restarts_at_zero_and_skips_the_hour_ending_there():
    members = frame([[1.0, NAN], [2.0, NAN], [3.0, 1.0], [4.0, 2.0]])
    acc = accumulate(members, start=members.index[1])
    assert acc.iloc[0].isna().all()
    assert acc.iloc[1].tolist() == [0.0, 0.0]
    assert acc.iloc[2].tolist() == [3.0, 1.0]
    assert acc.iloc[3].tolist() == [7.0, 3.0]


def test_summary_table_has_one_row_per_variable_model_and_time(sample):
    table = summary_table(sample)
    expected_rows = sum(len(sample.models_for(v)) for v in sample.data) * len(sample.time)
    assert len(table) == expected_rows
    assert table.columns.tolist() == [
        "time",
        "variable",
        "model",
        "members",
        "q05",
        "q10",
        "q25",
        "q50",
        "q75",
        "q90",
        "q95",
    ]
    valid = table.dropna(subset=["q10"])
    assert (valid["q05"] <= valid["q10"]).all()
    assert (valid["q10"] <= valid["q50"]).all()
    assert (valid["q50"] <= valid["q90"]).all()
    assert (valid["q90"] <= valid["q95"]).all()
