"""Unit tests for photopeak fitting on a polynomial continuum."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from hotspots.config import EnergyWindow, NuclideConfig, parse_config
from hotspots.peakfit import LineGroup, fit_group, gaussian_counts, line_groups, nuisance_lines
from hotspots.spectra import channel_edges_kev, fwhm_kev

SPECTRUM = parse_config({"input": {"csv": "a.csv"}}, Path(".")).spectrum
EDGES = channel_edges_kev(1024, SPECTRUM)
CENTRES = 0.5 * (EDGES[:-1] + EDGES[1:])


def test_fit_group_recovers_area_and_shift_of_single_line():
    group = LineGroup((661.7,), (510.0, 795.0))
    fwhm = fwhm_kev(661.7, SPECTRUM.fwhm_662_rel)
    true_shift = 5.3  # +0.8%, like the provided Cs-137 peak at 667 keV
    true_area = 24000.0
    continuum = 120.0 - 0.1 * (CENTRES - 650.0) + 2e-4 * (CENTRES - 650.0) ** 2
    spectrum = continuum + true_area * gaussian_counts(EDGES, 661.7 + true_shift, fwhm)
    variance = 6.0 * np.clip(spectrum, 1.0, None)

    fit = fit_group(spectrum, variance, EDGES, group, SPECTRUM.fwhm_662_rel)
    assert fit is not None
    assert fit.area == pytest.approx(true_area, rel=0.05)
    assert fit.energy_kev == pytest.approx(661.7 + true_shift, abs=2.0)
    assert fit.z > 50


def test_fit_group_handles_blended_line_group():
    # Ir-192 296/308/316 keV lines blend into one NaI peak with nuclear branching ratios.
    lines = (296.0, 308.5, 316.5)
    group = LineGroup(lines, (205.0, 410.0))
    true_area = 6000.0
    peak = sum(
        (true_area * w) * gaussian_counts(EDGES, e, fwhm_kev(e, SPECTRUM.fwhm_662_rel))
        for e, w in zip(lines, group.weights, strict=True)
    )
    continuum = 500.0 + 0.3 * (CENTRES - 300.0) + 0.002 * (CENTRES - 300.0) ** 2
    spectrum = continuum + peak
    variance = 6.0 * np.clip(spectrum, 1.0, None)

    fit = fit_group(spectrum, variance, EDGES, group, SPECTRUM.fwhm_662_rel)
    assert fit is not None
    assert fit.area == pytest.approx(true_area, rel=0.05)
    assert fit.z > 10


def test_fit_group_co57_uses_realistic_branching_ratio():
    # Co-57 122.1 keV (~85.6%) dominates 136.5 keV (~10.7%); centroid sits near 123.7 keV, not 129.3 keV.
    lines = (122.1, 136.5)
    group = LineGroup(lines, (65.0, 200.0))
    assert group.energy_kev == pytest.approx(123.7, abs=0.2)
    true_area = 10000.0
    peak = sum(
        (true_area * w) * gaussian_counts(EDGES, e, fwhm_kev(e, SPECTRUM.fwhm_662_rel))
        for e, w in zip(lines, group.weights, strict=True)
    )
    continuum = 300.0 + 0.2 * (CENTRES - 130.0)
    spectrum = continuum + peak
    variance = 6.0 * np.clip(spectrum, 1.0, None)

    fit = fit_group(spectrum, variance, EDGES, group, SPECTRUM.fwhm_662_rel)
    assert fit is not None
    assert fit.area == pytest.approx(true_area, rel=0.05)
    assert fit.chi2_dof < 0.01
    assert fit.order == 2


def test_shifted_peak_keeps_minimal_continuum_order_on_flat_background():
    group = LineGroup((661.7,), (510.0, 795.0))
    fwhm = fwhm_kev(661.7, SPECTRUM.fwhm_662_rel)
    spectrum = 100.0 + 50000.0 * gaussian_counts(EDGES, 667.0, fwhm)
    variance = 6.0 * np.clip(spectrum, 1.0, None)
    fit = fit_group(spectrum, variance, EDGES, group, SPECTRUM.fwhm_662_rel)
    assert fit is not None
    assert fit.order == 2


def test_nuisance_lines_merges_near_coincident_candidates():
    group = LineGroup((351.9,), (200.0, 460.0))
    kept = nuisance_lines(group, [295.2, 296.0, 308.5], SPECTRUM.fwhm_662_rel, separation_fwhm=1.0)
    # 295.2, 296.0 and 308.5 are within half a FWHM of each other -> merged into a single nuisance line.
    assert len(kept) == 1


def test_curved_continuum_without_peak_does_not_create_false_signal():
    group = LineGroup((296.0, 308.5, 316.5), (205.0, 410.0))
    # Smooth curved Compton continuum with no photopeak.
    x = (CENTRES - 300.0) / 100.0
    continuum = 2000.0 + 400.0 * x - 350.0 * x**2 + 180.0 * x**3
    variance = 6.0 * np.clip(continuum, 1.0, None)

    fit = fit_group(continuum, variance, EDGES, group, SPECTRUM.fwhm_662_rel)
    assert fit is not None
    assert abs(fit.z) < 2.0


def test_chi2_inflation_widens_sigma_when_model_misfits():
    group = LineGroup((661.7,), (510.0, 795.0))
    # Sharp artificial ripple in the continuum gives high chi2/dof.
    base = 1000.0 + 200.0 * np.sin(CENTRES / 7.0)
    variance = np.full_like(base, 100.0)

    fit = fit_group(base, variance, EDGES, group, SPECTRUM.fwhm_662_rel)
    assert fit is not None
    assert fit.chi2_dof > 5.0
    # Unscaled noise would be much smaller; chi2 scaling keeps z modest.
    assert abs(fit.z) < 3.0


def test_line_groups_guard_adjacent_own_lines():
    co = NuclideConfig(
        name="Co-60",
        present=None,
        lines_kev=(1173.2, 1332.5),
        windows=(
            EnergyWindow(peak=(1110, 1236), left=(1059, 1110), right=(1239, 1269)),
            EnergyWindow(peak=(1269, 1395), left=(1239, 1269), right=(1527, 1587)),
        ),
    )
    groups = line_groups(co, SPECTRUM.fwhm_662_rel)
    assert [g.lines_kev for g in groups] == [(1173.2,), (1332.5,)]
    # First group stops before 1332.5, second starts after 1173.2.
    assert groups[0].fit_range_kev[1] < 1332.5
    assert groups[1].fit_range_kev[0] > 1173.2


def test_nuisance_lines_filters_close_and_edge_lines():
    group = LineGroup((661.7,), (510.0, 795.0))
    kept = nuisance_lines(group, [515.0, 583.2, 609.3, 661.7, 790.0], SPECTRUM.fwhm_662_rel)
    # 583.2 is inside and well separated (> 1.5 FWHM from 661.7); 515/790 are too near edges; 609.3 is too close.
    assert kept == [583.2]


def test_fit_group_returns_none_when_too_few_channels():
    group = LineGroup((661.7,), (655.0, 667.0))  # only 4 channels
    spectrum = np.full(1024, 100.0)
    variance = np.full(1024, 600.0)
    assert fit_group(spectrum, variance, EDGES, group, SPECTRUM.fwhm_662_rel) is None
