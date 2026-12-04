import numpy as np
import pytest

from synthgen.model import (
    MONOTONE_BAND_CHANNELS,
    MONOTONE_FROM_M,
    NODES_M,
    TAIL_START_M,
    KernelModel,
    PlacedSource,
    decreasing_fit,
    estimate_count_scale,
    make_monotone,
    radial_basis,
)


def test_radial_basis_interpolates_inside_and_decays_in_tail():
    r = np.linspace(0, TAIL_START_M - 1e-9, 500)
    weights = radial_basis(r)
    np.testing.assert_allclose(weights.sum(axis=1), 1.0, atol=1e-12)
    assert (weights >= 0).all()
    at_nodes = radial_basis(NODES_M[:-1])
    np.testing.assert_allclose(at_nodes[:, :-1], np.eye(len(NODES_M))[:-1, :-1], atol=1e-12)

    around = radial_basis(np.array([TAIL_START_M - 1e-9, TAIL_START_M, TAIL_START_M + 1e-9]))
    np.testing.assert_allclose(around[:, -1], 1.0, atol=1e-6)

    tail = radial_basis(np.linspace(TAIL_START_M, 200, 100))[:, -1]
    assert (np.diff(tail) < 0).all()
    assert tail[-1] < 0.01


def test_decreasing_fit_pools_violators():
    np.testing.assert_allclose(decreasing_fit(np.array([3.0, 1.0, 2.0])), [3.0, 1.5, 1.5])
    np.testing.assert_allclose(decreasing_fit(np.array([1.0, 2.0, 3.0])), [2.0, 2.0, 2.0])
    np.testing.assert_allclose(decreasing_fit(np.array([5.0, 4.0, 1.0])), [5.0, 4.0, 1.0])
    noisy = np.array([10, 9.5, 9.8, 7, 7.4, 5, 5.1, 3])
    fitted = decreasing_fit(noisy)
    assert (np.diff(fitted) <= 0).all()
    assert fitted.sum() == pytest.approx(noisy.sum())  # Averages, does not clip.


def test_make_monotone_works_per_energy_band():
    nodes = len(NODES_M)
    kernel = np.zeros((nodes, 2 * MONOTONE_BAND_CHANNELS))
    falloff = 1.0 / (NODES_M**2 + 1)
    kernel[:, :MONOTONE_BAND_CHANNELS] = falloff[:, None]
    kernel[:, MONOTONE_BAND_CHANNELS:] = falloff[:, None]
    bumped = int(np.searchsorted(NODES_M, 10))
    kernel[bumped, :MONOTONE_BAND_CHANNELS] *= 3  # Noise bump in the first band only.
    fixed = make_monotone(kernel)
    np.testing.assert_array_equal(fixed[:, MONOTONE_BAND_CHANNELS:], kernel[:, MONOTONE_BAND_CHANNELS:])
    first = fixed[:, :MONOTONE_BAND_CHANNELS].sum(axis=1)
    assert (np.diff(first[NODES_M >= MONOTONE_FROM_M]) <= 1e-12).all()


def test_make_monotone_is_bounded_for_mixed_sign_noise():
    # Regression: rescaling by fitted/total exploded when noisy channels nearly cancel.
    rng = np.random.default_rng(1)
    kernel = rng.normal(0, 50, size=(len(NODES_M), MONOTONE_BAND_CHANNELS))
    kernel[:, 0] -= kernel.sum(axis=1)  # Band totals exactly zero.
    kernel[5, 0] += 1e-9
    kernel[:, 3] = 0.0  # An always-empty channel.
    fixed = make_monotone(kernel)
    assert np.abs(fixed).max() < 10 * np.abs(kernel).max()
    np.testing.assert_array_equal(fixed[:, 3], 0.0)
    assert (np.diff(fixed.sum(axis=1)[NODES_M >= MONOTONE_FROM_M]) <= 1e-9).all()


def test_make_monotone_removes_bumps_and_keeps_shape():
    totals = np.array([10, 12, 9, 8, 8.5, 7, 7.2, 6, 5, 4, 3, 3.1, 2, 1.5, 1.4, 1.6, 1.0])
    shape = np.linspace(1, 2, 8)
    kernel = np.outer(totals / shape.sum(), shape)
    fixed = make_monotone(kernel)
    fixed_totals = fixed.sum(axis=1)
    beyond = NODES_M >= MONOTONE_FROM_M
    assert (np.diff(fixed_totals[beyond]) <= 1e-12).all()
    np.testing.assert_array_equal(fixed[NODES_M < MONOTONE_FROM_M], kernel[NODES_M < MONOTONE_FROM_M])
    for row in fixed:
        np.testing.assert_allclose(row / row.sum(), shape / shape.sum())
    np.testing.assert_allclose(make_monotone(totals), fixed_totals)


@pytest.mark.parametrize(("scale", "expected"), [(6, 6), (1, 1), (12, 12)])
def test_estimate_count_scale(scale, expected):
    rng = np.random.default_rng(0)
    counts = scale * rng.poisson(5, size=(50, 64))
    counts[0, 0] = scale  # Guarantee the smallest multiple occurs.
    assert estimate_count_scale(counts) == expected
    assert estimate_count_scale(np.zeros((3, 3), dtype=int)) == 1


def test_expected_superposition_and_background_scale(toy_model):
    e = np.array([0.0, 3.0, 50.0])
    n = np.zeros(3)
    src = PlacedSource("Cs-137", 0.0, 0.0, strength=2.0)
    mean0, dose0, cps0 = toy_model.expected(e, n, [])
    mean1, dose1, cps1 = toy_model.expected(e, n, [src])
    mean2, dose2, _ = toy_model.expected(e, n, [src, src])
    np.testing.assert_allclose(mean2 - mean0, 2 * (mean1 - mean0))
    np.testing.assert_allclose(dose2 - dose0, 2 * (dose1 - dose0))
    assert cps1["Cs-137"][0] > cps1["Cs-137"][1] > cps1["Cs-137"][2] > 0
    np.testing.assert_allclose(cps1["Co-60"], 0)
    np.testing.assert_allclose(cps0["Cs-137"], 0)
    half, half_dose, _ = toy_model.expected(e, n, [], background_scale=0.5)
    np.testing.assert_allclose(half, mean0 * 0.5)
    np.testing.assert_allclose(half_dose, dose0 * 0.5)


def test_unknown_nuclide_is_rejected(toy_model):
    with pytest.raises(ValueError, match="Unsupported nuclide 'Ir-192'"):
        toy_model.expected(np.zeros(1), np.zeros(1), [PlacedSource("Ir-192", 0, 0)])


def test_model_save_load_round_trip(toy_model, tmp_path):
    path = tmp_path / "model.npz"
    toy_model.save(path)
    loaded = KernelModel.load(path)
    assert loaded.nuclides == toy_model.nuclides
    assert loaded.count_scale == 6 and loaded.dose_noise == pytest.approx(0.04)
    np.testing.assert_array_equal(loaded.background_spectrum, toy_model.background_spectrum)
    for nu in toy_model.nuclides:
        np.testing.assert_array_equal(loaded.spectrum_kernels[nu], toy_model.spectrum_kernels[nu])
        np.testing.assert_array_equal(loaded.dose_kernels[nu], toy_model.dose_kernels[nu])
