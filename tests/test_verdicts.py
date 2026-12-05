"""Unit tests for level 2 automatic verdicts, injection limits and cross-talk resistance."""

from __future__ import annotations

import dataclasses
import json
import math
from pathlib import Path

import numpy as np
import pytest

from hotspots.config import EnergyWindow, NuclideConfig, parse_config
from hotspots.dataset import SurveyGrid
from hotspots.peakfit import gaussian_counts
from hotspots.spectra import channel_edges_kev, fwhm_kev, nuclide_net_rate
from hotspots.verdicts import (
    NuclideVerdict,
    _candidates,
    compute_verdicts,
    detect,
    difference_spectrum,
    spectral_reference,
    spectral_test,
)

BASE_CFG = parse_config({"input": {"csv": "a.csv"}}, Path("."))
SPECTRUM = BASE_CFG.spectrum
EDGES = channel_edges_kev(600, SPECTRUM)  # 0..1800 keV, covers Co-57, Ir-192, Cs-137, Co-60
CENTRES = 0.5 * (EDGES[:-1] + EDGES[1:])

CS = NuclideConfig(
    name="Cs-137",
    present=None,
    lines_kev=(661.7,),
    windows=(EnergyWindow(peak=(615, 711), left=(510, 546), right=(729, 765)),),
)
CO60 = NuclideConfig(
    name="Co-60",
    present=None,
    lines_kev=(1173.2, 1332.5),
    windows=(
        EnergyWindow(peak=(1110, 1236), left=(1059, 1110), right=(1239, 1269)),
        EnergyWindow(peak=(1269, 1395), left=(1239, 1269), right=(1527, 1587)),
    ),
)
CO57 = NuclideConfig(
    name="Co-57",
    present=None,
    lines_kev=(122.1, 136.5),
    windows=(EnergyWindow(peak=(108, 147), left=(93, 105), right=(159, 177)),),
)
IR192 = NuclideConfig(
    name="Ir-192",
    present=None,
    lines_kev=(296.0, 308.5, 316.5, 468.1),
    windows=(EnergyWindow(peak=(285, 333), left=(255, 282), right=(336, 363)),),
)


def _line_template(lines_kev: tuple[float, ...], weights: tuple[float, ...] | None = None) -> np.ndarray:
    weights = weights or tuple(1.0 / len(lines_kev) for _ in lines_kev)
    template = np.zeros(EDGES.size - 1)
    for e, w in zip(lines_kev, weights, strict=True):
        template += w * gaussian_counts(EDGES, e, fwhm_kev(e, SPECTRUM.fwhm_662_rel))
    return template


def _make_grid(
    sources: list[tuple[tuple[float, float], float, np.ndarray]],
    *,
    shape: tuple[int, int] = (24, 24),
    seed: int = 0,
    valid: np.ndarray | None = None,
) -> SurveyGrid:
    """Compact synthetic grid with smooth background, scale-6 noise and optional sources."""
    rng = np.random.default_rng(seed)
    rows, cols = np.indices(shape)
    # Realistic sloping background continuum (higher at low energy).
    bg_ch = 40.0 * np.exp(-CENTRES / 400.0) + 12.0
    expected = np.broadcast_to(bg_ch, (*shape, EDGES.size - 1)).copy()
    dose = np.full(shape, 0.12)
    for (r0, c0), peak_cps, spec_unit in sources:
        falloff = 1.0 / (1.0 + ((rows - r0) ** 2 + (cols - c0) ** 2) / 6.0)
        expected += np.multiply.outer(falloff * peak_cps * SPECTRUM.live_time_s, spec_unit)
        dose += 0.01 * peak_cps * falloff
    counts = 6 * rng.poisson(np.clip(expected, 0.0, None) / 6.0)
    if valid is None:
        valid = np.ones(shape, dtype=bool)
    dose = np.where(valid, dose, np.nan)
    counts = np.where(valid[:, :, None], counts, 0)
    return SurveyGrid(
        easting=np.arange(float(shape[1])),
        northing=np.arange(float(shape[0])),
        height_m=np.where(valid, 1.0, np.nan),
        dose_usv_h=dose,
        counts=counts.astype(np.int64),
        valid=valid,
    )


def _cfg(*nuclides: NuclideConfig):
    return dataclasses.replace(BASE_CFG, nuclides=nuclides)


def test_auto_verdict_finds_a_clear_source_and_not_an_absent_one():
    cs_spec = _line_template((661.7,))
    (present,) = compute_verdicts(_make_grid([((12, 10), 30.0, cs_spec)]), _cfg(CS)).values()
    assert present == NuclideVerdict("Cs-137", True, "auto", present.score, present.details)
    assert present.score is not None and present.score > 10
    (absent,) = compute_verdicts(_make_grid([]), _cfg(CS)).values()
    assert not absent.present and absent.method == "auto" and absent.score is not None and absent.score < 5


@pytest.mark.parametrize("configured", [True, False])
def test_configured_verdict_wins_but_keeps_the_automatic_result(configured):
    cs_spec = _line_template((661.7,))
    grid = _make_grid([((12, 10), 30.0, cs_spec)] if not configured else [])
    (verdict,) = compute_verdicts(grid, _cfg(dataclasses.replace(CS, present=configured))).values()
    assert verdict.present is configured and verdict.method == "config"
    assert verdict.details["auto_present"] is (not configured)
    json.dumps(verdict.details, allow_nan=False)


def test_injected_co57_and_ir192_sources_are_detected_and_background_is_not():
    # Include a Compton shoulder below each peak to resemble a real detector response.
    co57_spec = _line_template((122.1, 136.5), (0.89, 0.11)) + 0.002 * (CENTRES < 90.0)
    ir192_spec = _line_template((296.0, 308.5, 316.5), (0.29, 0.30, 0.41)) + 0.0015 * (CENTRES < 200.0)
    grid = _make_grid([((8, 8), 18.0, co57_spec), ((16, 16), 12.0, ir192_spec)], seed=3)
    verdicts = compute_verdicts(grid, _cfg(CS, CO60, CO57, IR192))
    assert verdicts["Co-57"].present and verdicts["Co-57"].score > 5
    assert verdicts["Ir-192"].present and verdicts["Ir-192"].score > 5
    assert not verdicts["Cs-137"].present
    assert not verdicts["Co-60"].present


def test_strong_cs137_with_compton_continuum_and_sum_peak_does_not_fake_other_nuclides():
    # Very strong Cs-137 with realistic curved Compton continuum + 662+662=1324 keV sum peak (no 1173 keV line).
    compton = 0.006 * np.where(CENTRES < 480.0, 1.0 + 0.6 * np.exp(-(((CENTRES - 190.0) / 55.0) ** 2)), 0.0)
    sum_peak = 0.0005 * _line_template((1323.4,))
    strong_cs = _line_template((661.7,)) + compton + sum_peak
    grid = _make_grid([((12, 12), 2000.0, strong_cs)], seed=7)
    verdicts = compute_verdicts(grid, _cfg(CS, CO60, CO57, IR192))
    assert verdicts["Cs-137"].present
    # Co-60 needs both 1173 and 1332 keV, so the 1324 keV sum peak alone must not trigger it.
    assert not verdicts["Co-60"].present
    assert not verdicts["Co-57"].present
    assert not verdicts["Ir-192"].present


def test_missing_nodes_and_all_missing_grid_are_handled():
    cs_spec = _line_template((661.7,))
    valid = np.ones((24, 24), dtype=bool)
    valid[:3, :3] = False
    grid = _make_grid([((12, 12), 40.0, cs_spec)], valid=valid, seed=1)
    (v,) = compute_verdicts(grid, _cfg(CS)).values()
    assert v.present and v.score is not None

    empty = _make_grid([], shape=(6, 6), valid=np.zeros((6, 6), dtype=bool))
    (none_v,) = compute_verdicts(empty, _cfg(CS)).values()
    assert not none_v.present and none_v.score is None
    json.dumps(none_v.details, allow_nan=False)


def test_all_nan_dose_has_zero_cold_nodes_and_returns_no_score():
    cs_spec = _line_template((661.7,))
    base = _make_grid([((12, 10), 30.0, cs_spec)], seed=2)
    grid = dataclasses.replace(base, dose_usv_h=np.full(base.shape, np.nan))
    ref = spectral_reference(grid, BASE_CFG.spectra, SPECTRUM, (CS,))
    assert not ref.cold.any()

    diff, var, weight_sum = difference_spectrum(grid, ref, (12, 10), BASE_CFG.spectra.detection_smoothing_sigma_m)
    assert weight_sum == 0.0
    assert np.array_equal(diff, np.zeros(grid.n_channels))
    assert np.array_equal(var, np.zeros(grid.n_channels))

    (verdict,) = compute_verdicts(grid, _cfg(CS)).values()
    assert not verdict.present and verdict.score is None
    assert all(line["net_cps"] is None and line["fitted_keV"] is None for line in verdict.details["lines"])
    json.dumps(verdict.details, allow_nan=False)


def test_zero_weight_sum_and_zero_per_point_are_guarded():
    # Node (0, 0) has no valid neighbours within WEIGHT_TRUNCATE * sigma, so weight_sum == 0.
    valid = np.zeros((24, 24), dtype=bool)
    valid[18:, 18:] = True
    grid = _make_grid([], valid=valid, seed=4)
    ref = spectral_reference(grid, BASE_CFG.spectra, SPECTRUM, (CO60,))

    z_spec, fits, weight_sum = spectral_test(grid, CO60, ref, (0, 0), sigma_m=0.5)
    assert math.isnan(z_spec)
    assert fits == [None, None]
    assert weight_sum == 0.0

    # When live_time_s == 0 (per_point == 0) despite a valid fit, detect must not divide by zero.
    cs_spec = _line_template((661.7,))
    full_grid = _make_grid([((12, 10), 30.0, cs_spec)], seed=5)
    rate = nuclide_net_rate(full_grid, CS, SPECTRUM)
    zero_lt_ref = dataclasses.replace(spectral_reference(full_grid, BASE_CFG.spectra, SPECTRUM, (CS,)), live_time_s=0.0)
    score, details = detect(full_grid, CS, rate, BASE_CFG.spectra, reference=zero_lt_ref)
    assert score is not None
    assert all(line["net_cps"] is None for line in details["lines"])
    json.dumps(details, allow_nan=False)


def test_tied_plateau_does_not_starve_distinct_secondary_hotspot():
    z = np.zeros((20, 20), dtype=float)
    z[2:5, 2:5] = 10.0  # 9 tied pixels within radius_px=(2, 2), exceeding MAX_CANDIDATES
    z[15, 15] = 6.0  # distinct secondary hotspot well outside the plateau
    z[15, 3] = 1.0  # below CANDIDATE_MIN_Z, must not be selected

    selected = _candidates(z, (2, 2))
    assert selected == [(2, 2), (15, 15)]
