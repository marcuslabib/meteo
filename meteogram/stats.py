"""Statistics across ensemble members (the columns of a time x member table)."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

from meteogram.ensemble import Ensemble

QUANTILES = (0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95)


def quantiles(members: pd.DataFrame, levels: Sequence[float] = QUANTILES) -> pd.DataFrame:
    """Per time step quantiles over the members that have data; columns are the levels.

    The k-th smallest of n members is taken as the k/(n+1) quantile (Weibull plotting
    position): if the observation behaves like one more member, it lies below it with that
    probability, so a band from level p to q holds it with probability q - p. Pandas'
    default (k-1)/(n-1) makes bands narrower: a 10-90 % band of 20 members holds only about
    72 %. Levels below 1/(n+1) or above n/(n+1) give the lowest or highest member.
    """
    values = members.to_numpy(dtype=float)
    result = np.full((len(values), len(levels)), np.nan)
    has_data = ~np.isnan(values).all(axis=1)
    if has_data.any():
        result[has_data] = np.nanquantile(
            values[has_data], list(levels), axis=1, method="weibull"
        ).T
    return pd.DataFrame(result, index=members.index, columns=list(levels))


def exceedance_probability(members: pd.DataFrame, threshold: float) -> pd.Series:
    """Fraction (0..1) of members with data whose value is >= threshold; NaN without data."""
    count = members.notna().sum(axis=1)
    hits = (members >= threshold).sum(axis=1)
    return (hits / count).where(count > 0)


def accumulate(members: pd.DataFrame, start: pd.Timestamp | None = None) -> pd.DataFrame:
    """Running sum per member; time steps without data stay NaN.

    With ``start`` (one of the index's time stamps) each member's sum restarts at 0 there
    and covers only later steps; earlier steps are NaN.
    """
    if start is None:
        return members.cumsum()
    window = members.loc[start:].copy()
    # The value stamped ``start`` is the hour ending at ``start``, i.e. before it.
    window.iloc[0] = 0.0
    return window.cumsum().reindex(members.index)


def summary_table(ensemble: Ensemble, levels: Sequence[float] = QUANTILES) -> pd.DataFrame:
    """Long format: one row per (variable, model, time) with member count and quantiles."""
    frames = []
    for variable in ensemble.data:
        for model in ensemble.models_for(variable):
            members = ensemble.members(variable, model)
            table = quantiles(members, levels)
            table.columns = [f"q{round(level * 100):02d}" for level in levels]
            table.insert(0, "members", members.notna().sum(axis=1))
            table.insert(0, "model", model)
            table.insert(0, "variable", variable)
            frames.append(table.reset_index())
    return pd.concat(frames, ignore_index=True)
