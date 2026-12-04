"""Fidelity tests against the provided reference dataset."""

import numpy as np
import pytest
from conftest import ENERGY_KEV, REPO_ROOT

from synthgen.dataset import derive_grid, load_dataset
from synthgen.generation import generate
from synthgen.model import (
    LIVE_TIME_S,
    MONOTONE_FROM_M,
    PlacedSource,
    fit_kernels,
    model_from_coefficients,
    pearson_chi2,
    radial_basis,
)
from synthgen.scene import load_scene


def test_reference_dataset_structure(reference):
    dataset, _ = reference
    grid = dataset.grid()
    assert dataset.n_points == 10201 and dataset.n_channels == 1024
    assert (grid.nx, grid.ny, grid.step_x, grid.step_y) == (101, 101, 1.0, 1.0)
    assert dataset.raster is not None and dataset.raster.transform.step_y == 1.0


def test_grid_derivation_ignores_row_order(reference):
    dataset, _ = reference
    perm = np.random.default_rng(0).permutation(dataset.n_points)
    grid = derive_grid(dataset.e[perm], dataset.n[perm])
    assert (grid.nx, grid.ny) == (101, 101)
    with pytest.raises(ValueError, match="duplicate"):
        derive_grid(np.r_[dataset.e, dataset.e[:1]], np.r_[dataset.n, dataset.n[:1]])


def test_learned_noise_parameters(reference_model):
    assert reference_model.count_scale == 6
    assert reference_model.dose_noise == pytest.approx(0.039, abs=0.003)
    assert reference_model.background_dose_usv_h == pytest.approx(0.124, abs=0.01)
    assert reference_model.diagnostics["dose_noise_method"] == "csv_vs_geotiff"


def test_held_out_fidelity(reference):
    """Fit on one checkerboard half and predict the other half."""
    dataset, sources = reference
    grid = dataset.grid()
    train = (grid.ix + grid.iy) % 2 == 0
    test = ~train
    nuclides, spec_coef, dose_coef = fit_kernels(dataset, sources, points=train)
    model = model_from_coefficients(nuclides, spec_coef, dose_coef, 6, 0.039)
    mean, dose, _ = model.expected(dataset.e[test], dataset.n[test], sources)
    observed = dataset.spectra[test]
    band = (ENERGY_KEV >= 30) & (ENERGY_KEV < 1600)
    assert pearson_chi2(observed[:, band], mean[:, band], 6) < 1.10

    def window_z(low, high):
        window = (ENERGY_KEV >= low) & (ENERGY_KEV < high)
        expected = mean[:, window].sum(1)
        return (observed[:, window].sum(1) - expected) / np.sqrt(6 * expected)

    for low, high in [(1110, 1400), (1400, 1520)]:  # Co-60 lines and K-40: pure counting noise.
        z = window_z(low, high)
        assert abs(z.mean()) < 0.1 and 0.9 < z.std() < 1.1
    z = window_z(635, 695)  # Cs-137 keeps a known misfit at the disc edge.
    assert abs(z.mean()) < 0.25 and z.std() < 2.2
    rel = dataset.h10_sv_h[test] * 1e6 / dose - 1
    assert abs(rel.mean()) < 0.01 and rel.std() < 0.05


def test_kernels_fall_off_without_rings(reference_model):
    r = np.linspace(0, 80, 801)
    weights = radial_basis(r)
    for nuclide in reference_model.nuclides:
        cps = weights @ reference_model.spectrum_kernels[nuclide].sum(axis=1) / LIVE_TIME_S
        dose = weights @ reference_model.dose_kernels[nuclide]
        beyond = r[1:] > MONOTONE_FROM_M
        assert (np.diff(cps)[beyond] <= 1e-9).all(), nuclide
        assert (np.diff(dose)[beyond] <= 1e-9).all(), nuclide


@pytest.mark.parametrize(("background_scale", "strength"), [(0.0, 1.0), (1.0, 10.0)])
def test_sampled_mean_has_no_rings_and_matches_truth(reference_model, background_scale, strength):
    # Regression: negative kernel channels were clipped only after summing, which
    # created outward rises and made the truth count rate differ from the sampled mean.
    r = np.linspace(0, 80, 801)
    background = reference_model.background_spectrum.sum() * background_scale
    for nuclide in reference_model.nuclides:
        assert (reference_model.spectrum_kernels[nuclide] >= 0).all()
        source = [PlacedSource(nuclide, 0.0, 0.0, strength)]
        mean, _, cps = reference_model.expected(r, np.zeros_like(r), source, background_scale)
        excess = mean.sum(axis=1) - background
        assert (np.diff(excess)[r[1:] > MONOTONE_FROM_M] <= 1e-6 * excess.max()).all(), nuclide
        np.testing.assert_allclose(cps[nuclide] * LIVE_TIME_S, excess, rtol=1e-9, atol=1e-9)


def _fingerprint(dataset):
    h = dataset.h10_sv_h * 1e6
    spectra = dataset.spectra
    total = spectra.sum(axis=1)
    summed = spectra.sum(axis=0).astype(float)
    window = (ENERGY_KEV > 640) & (ENERGY_KEV < 695)
    cs_centroid = (summed[window] * ENERGY_KEV[window]).sum() / summed[window].sum()
    return {
        "h_median": np.median(h),
        "h_p99": np.percentile(h, 99),
        "h_max": h.max(),
        "above_1": (h >= 1).sum(),
        "above_10": (h >= 10).sum(),
        "count_median": np.median(total),
        "empty_channels": int((spectra == 0).all(axis=0).sum()),
        "corr": np.corrcoef(total, h)[0, 1],
        "cs_centroid": cs_centroid,
        "raster_rel_std": np.std(dataset.raster_at_points() / dataset.h10_sv_h - 1),
    }


def test_replica_scenario_reproduces_reference(reference, reference_model, tmp_path):
    dataset, _ = reference
    scene = load_scene(REPO_ROOT / "synthetic" / "scenarios" / "replica.json")
    generate(scene, reference_model, tmp_path)
    real, synth = _fingerprint(dataset), _fingerprint(load_dataset(tmp_path))
    assert synth["empty_channels"] == real["empty_channels"]
    assert synth["h_median"] == pytest.approx(real["h_median"], rel=0.03)
    assert synth["h_p99"] == pytest.approx(real["h_p99"], rel=0.1)
    assert synth["h_max"] == pytest.approx(real["h_max"], rel=0.2)
    assert synth["above_1"] == pytest.approx(real["above_1"], rel=0.03)
    assert synth["above_10"] == pytest.approx(real["above_10"], abs=4)
    # Known limitation: the fixed tail beyond 20 m under-predicts low-energy counts by about 1 %.
    assert synth["count_median"] == pytest.approx(real["count_median"], rel=0.015)
    assert synth["corr"] == pytest.approx(real["corr"], abs=0.02)
    assert synth["cs_centroid"] == pytest.approx(real["cs_centroid"], abs=0.5)
    assert synth["raster_rel_std"] == pytest.approx(real["raster_rel_std"], abs=0.006)


def test_moved_scenario_follows_its_sources(reference_model, tmp_path):
    scene = load_scene(REPO_ROOT / "synthetic" / "scenarios" / "moved.json")
    generate(scene, reference_model, tmp_path)
    data = load_dataset(tmp_path)
    grid = data.grid()
    co = data.spectra[:, (ENERGY_KEV >= 1110) & (ENERGY_KEV < 1400)].sum(1)
    cs = data.spectra[:, (ENERGY_KEV >= 635) & (ENERGY_KEV < 695)].sum(1)
    h = data.h10_sv_h

    def peak(values):
        i = np.argmax(values)
        return grid.ix[i], grid.iy[i]

    assert np.hypot(*np.subtract(peak(h), (75, 72))) <= 2
    assert np.hypot(*np.subtract(peak(co), (75, 72))) <= 3
    assert np.hypot(*np.subtract(peak(cs), (22, 70))) <= 3
