from pathlib import Path

import pytest

from meteogram import api
from meteogram.ensemble import Ensemble, parse

DATA = Path(__file__).parent / "data"
SAMPLE = DATA / "ensemble_4models.json"


@pytest.fixture
def sample_path() -> Path:
    return SAMPLE


@pytest.fixture
def sample() -> Ensemble:
    params, payload, runs = api.load_response(SAMPLE)
    ensemble = parse(payload, params["hourly"].split(","), params["models"].split(","))
    ensemble.runs = runs
    return ensemble
