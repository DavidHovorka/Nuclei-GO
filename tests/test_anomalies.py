import dataclasses
from pathlib import Path

import numpy as np
import pytest
from survey_helpers import ORIGIN

from hotspots.anomalies import _known_line, find_features
from hotspots.config import EnergyWindow, NuclideConfig, parse_config
from hotspots.dataset import SurveyGrid
from hotspots.spectra import fwhm_kev
from hotspots.stripping import StrippingResult

N = 50
CHANNELS = 600  # 0 to 1800 keV
IR = NuclideConfig("Ir-192", None, (316.5,), (EnergyWindow(peak=(285, 333), left=(255, 282), right=(336, 363)),))


def _config():
    return dataclasses.replace(parse_config({"input": {"csv": "a.csv"}}, Path(".")), nuclides=(IR,))


def _grid(line_kev: float | None = None, shape: str = "compact", counts: float = 400.0, seed: int = 0) -> SurveyGrid:
    """Poisson spectra of a smooth background, optionally with a local photopeak (compact patch or diagonal line)."""
    rng = np.random.default_rng(seed)
    energy = 3.0 * np.arange(CHANNELS) + 1.5
    mean = np.tile(60.0 * np.exp(-energy / 350.0) + 2.0, (N, N, 1))
    if line_kev is not None:
        sigma = fwhm_kev(line_kev, 0.07) / 2.355
        peak = counts * 3.0 * np.exp(-0.5 * ((energy - line_kev) / sigma) ** 2) / (sigma * np.sqrt(2 * np.pi))
        rows, cols = np.indices((N, N))
        if shape == "compact":
            strength = np.exp(-0.5 * ((rows - 30) ** 2 + (cols - 15) ** 2) / 2.0**2)
        else:  # a line from (row 40, col 5) to (row 15, col 30), about 1.5 m wide
            strength = np.exp(-0.5 * ((rows + cols - 45) / np.sqrt(2)) ** 2 / 1.0**2) * ((cols >= 5) & (cols <= 30))
        mean += strength[..., None] * peak
    return SurveyGrid(
        easting=ORIGIN[0] + np.arange(N, dtype=float),
        northing=ORIGIN[1] + np.arange(N, dtype=float),
        height_m=np.full((N, N), 1.05),
        dose_usv_h=np.full((N, N), 0.1),
        counts=rng.poisson(mean).astype(np.int64),
    )


def _scan(grid):
    return find_features(grid, _config(), StrippingResult(rates={}), set())


def test_background_only_gives_no_feature():
    assert _scan(_grid()) == []


def test_compact_local_peak_is_found_and_described():
    (feature,) = _scan(_grid(line_kev=420.0))
    assert feature.energy_kev == pytest.approx(420.0, abs=8.0)
    assert (feature.row, feature.col) == pytest.approx((30, 15), abs=2)
    assert not feature.linear and feature.area_m2 < 60
    assert feature.peak_z >= 5 and feature.map_z >= 8
    assert feature.known_line is None
    assert feature.as_dict()["energy_keV"] == round(feature.energy_kev, 1)


def test_linear_feature_is_reported_once_as_a_line():
    (feature,) = _scan(_grid(line_kev=420.0, shape="line", counts=250.0))
    assert feature.linear and feature.length_m > 3 * feature.width_m


def test_peak_at_a_candidate_line_is_labelled():
    (feature,) = _scan(_grid(line_kev=316.5))
    assert feature.known_line == "Ir-192 316.5 keV (candidate)"
    assert _known_line(316.0, _config(), {"Ir-192"}, 0.07) == "Ir-192 316.5 keV (present candidate)"
    assert _known_line(1460.0, _config(), set(), 0.07) == "K-40 1460.8 keV (natural)"
    assert _known_line(384.0, _config(), set(), 0.07) is None


def test_peak_of_a_present_candidate_is_not_reported():
    grid = _grid(line_kev=316.5)
    assert find_features(grid, _config(), StrippingResult(rates={}), {"Ir-192"}) == []


def test_local_difference_variance_includes_the_overlap_of_inner_area_and_ring():
    from hotspots.anomalies import _local_difference

    grid = _grid()
    grid = dataclasses.replace(grid, counts=np.full_like(grid.counts, 100))
    regressors = np.zeros((*grid.shape, 0))
    diff, variance = _local_difference(grid, (25, 25), 2.0, 1, regressors)
    assert np.allclose(diff, 0.0, atol=1e-9)  # a flat survey has no local peak
    rows, cols = np.indices(grid.shape)
    d2 = (rows - 25.0) ** 2 + (cols - 25.0) ** 2
    weights = np.exp(-0.5 * d2 / 4.0) * (d2 <= 36.0)
    ring = (d2 >= 25.0) & (d2 <= 144.0)
    coefficient = weights.copy()
    coefficient[ring] -= weights.sum() / ring.sum()
    np.testing.assert_allclose(variance, 100.0 * (coefficient**2).sum())
