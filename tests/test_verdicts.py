import dataclasses
import json
from pathlib import Path

import numpy as np
import pytest
from scipy.stats import norm

from hotspots.config import EnergyWindow, NuclideConfig, parse_config
from hotspots.dataset import SurveyGrid
from hotspots.spectra import channel_edges_kev
from hotspots.verdicts import NuclideVerdict, compute_verdicts

EDGES = channel_edges_kev(400, parse_config({"input": {"csv": "a.csv"}}, Path(".")).spectrum)
CS = NuclideConfig(
    name="Cs-137",
    present=None,
    lines_kev=(661.7,),
    windows=(EnergyWindow(peak=(615, 711), left=(510, 546), right=(729, 765)),),
)


def _grid(source_cps: float, seed: int = 0) -> SurveyGrid:
    """30 x 30 m grid, flat continuum, a Cs-137 line whose rate falls off around the centre."""
    rng = np.random.default_rng(seed)
    rows, cols = np.indices((30, 30))
    falloff = 1.0 / (1.0 + ((rows - 15) ** 2 + (cols - 12) ** 2) / 4.0)
    line = norm.cdf(EDGES[1:], 661.7, 19.7) - norm.cdf(EDGES[:-1], 661.7, 19.7)
    expected = 20.0 + np.multiply.outer(falloff * source_cps * 180.0, line)
    counts = 6 * rng.poisson(expected / 6)
    return SurveyGrid(
        easting=np.arange(30.0),
        northing=np.arange(30.0),
        height_m=np.ones((30, 30)),
        dose_usv_h=np.ones((30, 30)),
        counts=counts.astype(np.int64),
    )


def _config(present):
    cfg = parse_config({"input": {"csv": "a.csv"}}, Path("."))
    return dataclasses.replace(cfg, nuclides=(dataclasses.replace(CS, present=present),))


def test_auto_verdict_finds_a_clear_source_and_not_an_absent_one():
    (present,) = compute_verdicts(_grid(30.0), _config(None)).values()
    assert present == NuclideVerdict("Cs-137", True, "auto", present.score, present.details)
    assert present.score > 10
    (absent,) = compute_verdicts(_grid(0.0), _config(None)).values()
    assert not absent.present and absent.method == "auto" and absent.score < 5


@pytest.mark.parametrize("configured", [True, False])
def test_configured_verdict_wins_but_keeps_the_automatic_result(configured):
    (verdict,) = compute_verdicts(_grid(30.0 if not configured else 0.0), _config(configured)).values()
    assert verdict.present is configured and verdict.method == "config"
    assert verdict.details["auto_present"] is (not configured)
    json.dumps(verdict.details, allow_nan=False)
