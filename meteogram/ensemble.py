"""Turn an Open-Meteo ensemble response into per-variable member tables."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

# Response keys look like "{variable}[_memberNN][_{model}]". The un-numbered key is the
# control run (stored as member 0); the model suffix is absent when only one model was
# requested, and may differ from the requested name (gfs_seamless -> ncep_gefs_seamless).
_KEY_SUFFIX = re.compile(r"^(?:_member(?P<member>\d+))?(?:_(?P<model>\w+))?$")


@dataclass
class Ensemble:
    latitude: float
    longitude: float
    elevation: float
    time: pd.DatetimeIndex
    """Full hours in UTC."""
    units: dict[str, str]
    data: dict[str, pd.DataFrame]
    """Per variable: index = ``time``, columns = MultiIndex (model, member)."""
    runs: dict[str, pd.Timestamp] = field(default_factory=dict)
    """Initialisation time (UTC) of the run per model, where known."""

    @property
    def models(self) -> list[str]:
        seen: dict[str, None] = {}
        for frame in self.data.values():
            seen.update(dict.fromkeys(frame.columns.get_level_values("model")))
        return list(seen)

    def models_for(self, variable: str) -> list[str]:
        return list(dict.fromkeys(self.data[variable].columns.get_level_values("model")))

    def members(self, variable: str, model: str) -> pd.DataFrame:
        """Time x member table for one model."""
        return self.data[variable][model]

    def member_count(self, model: str) -> int:
        """Members of ``model`` that carry at least one value, over all variables."""
        counts = [
            int(self.members(variable, model).notna().any().sum())
            for variable in self.data
            if model in self.models_for(variable)
        ]
        return max(counts, default=0)

    def step_at_or_before(self, when: pd.Timestamp) -> pd.Timestamp:
        """Last time step not after ``when``; ValueError if ``when`` is outside the data."""
        if not self.time[0] <= when <= self.time[-1]:
            raise ValueError(
                f"{when.tz_convert('UTC'):%Y-%m-%d %H:%MZ} is outside the forecast "
                f"({self.time[0]:%Y-%m-%d %H:%MZ} – {self.time[-1]:%Y-%m-%d %H:%MZ})"
            )
        # The index counts seconds, and pandas refuses to look up a time it cannot hold.
        return self.time[self.time.searchsorted(when.floor("s"), side="right") - 1]


def parse(payload: dict[str, Any], variables: Sequence[str], models: Sequence[str]) -> Ensemble:
    hourly = payload["hourly"]
    units = payload.get("hourly_units", {})
    raw_time = hourly["time"]
    if raw_time and isinstance(raw_time[0], str):
        raise ValueError("response has ISO times; request it with timeformat=unixtime")
    time = pd.to_datetime(raw_time, unit="s", utc=True).rename("time")
    if (time != time.floor("h")).any():
        raise ValueError(
            "time steps are not full UTC hours; fetch the data again (requested with timezone=GMT)"
        )

    longest_first = sorted(variables, key=len, reverse=True)
    columns: dict[str, dict[tuple[str, int], np.ndarray]] = {v: {} for v in variables}
    variable_units: dict[str, str] = {}
    for key, values in hourly.items():
        if key == "time":
            continue
        variable, member, model = _split_key(key, longest_first, models)
        columns[variable][(model, member)] = np.asarray(values, dtype=float)
        variable_units.setdefault(variable, units.get(key, ""))

    data = {}
    for variable, series in columns.items():
        if not series:
            continue
        frame = pd.DataFrame(series, index=time)
        frame.columns = frame.columns.set_names(["model", "member"])
        data[variable] = frame

    return Ensemble(
        latitude=payload["latitude"],
        longitude=payload["longitude"],
        elevation=payload.get("elevation", float("nan")),
        time=time,
        units=variable_units,
        data=data,
    )


def _split_key(
    key: str, variables_longest_first: Sequence[str], models: Sequence[str]
) -> tuple[str, int, str]:
    # Longest match first, so e.g. "cloud_cover_low_x" is not read as cloud_cover from "low_x".
    for variable in variables_longest_first:
        if key == variable or key.startswith(variable + "_"):
            match = _KEY_SUFFIX.match(key[len(variable) :])
            if match:
                break
    else:
        raise ValueError(f"response key {key!r} matches none of the requested variables")

    member = int(match["member"]) if match["member"] else 0
    model = match["model"]
    if model is None:
        if len(models) != 1:
            raise ValueError(f"response key {key!r} has no model suffix but {len(models)} models")
        model = models[0]
    return variable, member, model
