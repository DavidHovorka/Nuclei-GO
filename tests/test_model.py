import numpy as np
import pytest

from synthgen.dataset import Dataset
from synthgen.errors import SynthgenError
from synthgen.model import (
    MONOTONE_BAND_CHANNELS,
    MONOTONE_FROM_M,
    NODES_M,
    TAIL_START_M,
    KernelModel,
    PlacedSource,
    decreasing_fit,
    estimate_count_scale,
    estimate_dose_noise,
    fit_kernels,
    make_monotone,
    model_from_coefficients,
    pearson_chi2,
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
    np.testing.assert_allclose(fixed[:, MONOTONE_BAND_CHANNELS:], kernel[:, MONOTONE_BAND_CHANNELS:], rtol=1e-12)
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


def test_make_monotone_output_is_non_negative():
    rng = np.random.default_rng(2)
    kernel = rng.normal(5, 20, size=(len(NODES_M), 3 * MONOTONE_BAND_CHANNELS))
    fixed = make_monotone(kernel)
    assert (fixed >= 0).all()
    for start in range(0, fixed.shape[1], MONOTONE_BAND_CHANNELS):
        totals = fixed[:, start : start + MONOTONE_BAND_CHANNELS].sum(axis=1)
        assert (np.diff(totals[NODES_M >= MONOTONE_FROM_M]) <= 1e-9).all()


def test_make_monotone_fills_a_leading_empty_node():
    # Regression: a zero node before the first non-zero one kept total 0 instead of the fitted value.
    kernel = np.zeros((len(NODES_M), MONOTONE_BAND_CHANNELS))
    first_far = int(np.argmax(NODES_M >= MONOTONE_FROM_M))
    kernel[first_far + 1, 0] = 2.0
    totals = make_monotone(kernel).sum(axis=1)
    assert totals[first_far] == pytest.approx(1.0) and totals[first_far + 1] == pytest.approx(1.0)


def test_fit_ties_weak_nodes_instead_of_dropping_them():
    # Regression: dropping weakly supported nodes left their observations to bias the background.
    angles = np.linspace(0, 2 * np.pi, 8, endpoint=False)
    radii = [r for r in NODES_M if r >= 1] + [25.0, 30.0, 40.0]
    e = [0.0, 0.5] + [r * np.cos(a) for r in radii for a in angles]
    n = [0.0, 0.0] + [r * np.sin(a) for r in radii for a in angles]
    e, n = np.array(e), np.array(n)
    kernel_nodes = 100.0 / (1 + np.maximum(NODES_M, 1.0) ** 2)  # Inner nodes equal the 1 m node.
    background = 10.0
    profile = radial_basis(np.hypot(e, n)) @ kernel_nodes
    spectra = background + np.outer(profile, [1.0, 2.0, 3.0, 4.0])
    dose = 0.1 + profile / 50
    dataset = Dataset(e=e, n=n, z=np.full(len(e), 1.05), h10_sv_h=dose * 1e-6, spectra=spectra, raster=None, sha256="")
    source = [PlacedSource("Cs-137", 0.0, 0.0)]
    model = model_from_coefficients(*fit_kernels(dataset, source), 1, 0.0)
    np.testing.assert_allclose(model.background_spectrum, background, rtol=1e-9)
    mean, fitted_dose, _ = model.expected(e, n, source)
    np.testing.assert_allclose(mean, spectra, rtol=1e-9)
    np.testing.assert_allclose(fitted_dose, dose, rtol=1e-9)


def test_monotone_constraint_keeps_tied_nodes_equal():
    # Regression: the monotone step changed the supported 1 m node after weak inner
    # nodes were tied to it, so the returned kernel broke the ties.
    angles = np.linspace(0, 2 * np.pi, 8, endpoint=False)
    radii = [r for r in NODES_M if r >= 1] + [25.0, 30.0]
    e = np.array([0.0, 0.5] + [r * np.cos(a) for r in radii for a in angles])
    n = np.array([0.0, 0.0] + [r * np.sin(a) for r in radii for a in angles])
    kernel_nodes = 200.0 / (1 + NODES_M**2)
    kernel_nodes[NODES_M <= 1.0] = 50.0  # Rises from 1 m to 1.5 m, so the constraint must change 1 m.
    profile = radial_basis(np.hypot(e, n)) @ kernel_nodes
    spectra = 10.0 + np.outer(profile, [1.0, 1.0])
    dataset = Dataset(e=e, n=n, z=np.full(len(e), 1.05), h10_sv_h=(0.1 + profile / 50) * 1e-6, spectra=spectra,
                      raster=None, sha256="")  # fmt: skip
    _, spec_coef, dose_coef = fit_kernels(dataset, [PlacedSource("Cs-137", 0.0, 0.0)])
    kernel = spec_coef[1 : 1 + len(NODES_M)]
    one_metre = int(np.argmax(NODES_M == 1.0))
    for inner in np.nonzero(NODES_M < 1.0)[0]:
        np.testing.assert_allclose(kernel[inner], kernel[one_metre])
    totals = kernel.sum(axis=1)
    assert (np.diff(totals[NODES_M >= MONOTONE_FROM_M]) <= 1e-9).all()
    assert totals[one_metre] != pytest.approx(100.0)  # The constraint did change the target.
    np.testing.assert_allclose(make_monotone(kernel), kernel)  # Already constrained; stays tied.


def test_make_monotone_removes_bumps_and_keeps_shape():
    totals = np.array([10, 12, 9, 8, 8.5, 7, 7.2, 6, 5, 4, 3, 3.1, 2, 1.5, 1.4, 1.6, 1.0])
    shape = np.linspace(1, 2, 8)
    kernel = np.outer(totals / shape.sum(), shape)
    fixed = make_monotone(kernel)
    fixed_totals = fixed.sum(axis=1)
    beyond = NODES_M >= MONOTONE_FROM_M
    assert (np.diff(fixed_totals[beyond]) <= 1e-12).all()
    np.testing.assert_allclose(fixed[NODES_M < MONOTONE_FROM_M], kernel[NODES_M < MONOTONE_FROM_M], rtol=1e-12)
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
    with pytest.raises(SynthgenError, match="unsupported nuclide; this model supports Co-60, Cs-137") as info:
        toy_model.expected(np.zeros(1), np.zeros(1), [PlacedSource("Ir-192", 0, 0)])
    assert "Ir-192" not in str(info.value)


@pytest.mark.parametrize("name", ["../../unrelated", "Cs-137/x", "", "cs137"])
def test_model_rejects_unsafe_nuclide_names(toy_model, name):
    # Regression: nuclide names from a model file became truth file names without validation.
    with pytest.raises(SynthgenError, match="invalid nuclide name"):
        KernelModel(
            nuclides=(name,),
            background_spectrum=toy_model.background_spectrum,
            background_dose_usv_h=0.1,
            spectrum_kernels={name: toy_model.spectrum_kernels["Cs-137"]},
            dose_kernels={name: toy_model.dose_kernels["Cs-137"]},
            count_scale=6,
            dose_noise=0.04,
        )


def test_loading_a_corrupt_model_fails_cleanly(tmp_path):
    path = tmp_path / "model.npz"
    path.write_bytes(b"not a model")
    with pytest.raises(SynthgenError, match="not a valid synthgen model"):
        KernelModel.load(path)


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


def test_unknown_model_nuclide_names_are_not_echoed(toy_model):
    model = KernelModel(
        nuclides=("Xx-123",),
        background_spectrum=toy_model.background_spectrum,
        background_dose_usv_h=0.1,
        spectrum_kernels={"Xx-123": toy_model.spectrum_kernels["Cs-137"]},
        dose_kernels={"Xx-123": toy_model.dose_kernels["Cs-137"]},
        count_scale=6,
        dose_noise=0.04,
    )
    with pytest.raises(SynthgenError, match="supports 1 other nuclide") as info:
        model.check_nuclide("Cs-137")
    assert "Xx-123" not in str(info.value)


def test_tie_matrix_error_names_no_nuclide():
    from synthgen.model import _tie_matrix

    blocks = [np.arange(1, 1 + len(NODES_M))]
    with pytest.raises(SynthgenError, match="reference nuclide 1"):
        _tie_matrix(np.zeros(1 + len(NODES_M), dtype=bool), blocks)


@pytest.mark.parametrize("content", [b"", b"PK\x03\x04"])
def test_empty_or_truncated_model_files_fail_cleanly(tmp_path, content):
    path = tmp_path / "model.npz"
    path.write_bytes(content)
    with pytest.raises(SynthgenError, match="not a valid synthgen model"):
        KernelModel.load(path)


def test_model_with_infinite_count_scale_fails_cleanly(toy_model, tmp_path):
    import json

    path = tmp_path / "model.npz"
    toy_model.save(path)
    with np.load(path) as data:
        arrays = {k: data[k] for k in data.files}
    meta = json.loads(str(arrays.pop("meta")))
    meta["count_scale"] = float("inf")
    np.savez(path, meta=np.array(json.dumps(meta)), **arrays)
    with pytest.raises(SynthgenError, match="not a valid synthgen model"):
        KernelModel.load(path)


def _tie_groups_hold(kernel: np.ndarray, groups: np.ndarray) -> bool:
    return all(np.allclose(kernel[groups == g], kernel[groups == g][0]) for g in np.unique(groups))


def _fit_tie_groups(dataset: Dataset, sources) -> tuple[np.ndarray, np.ndarray]:
    """Spectral and dose tie-group labels of the first kernel block, as fit_kernels derives them."""
    from synthgen.model import MIN_SPECTRAL_NODE_WEIGHT, _design, _tie_matrix

    weight = np.abs(_design(dataset.e, dataset.n, ("Cs-137",), sources)).sum(axis=0)
    idx = np.arange(1, 1 + len(NODES_M))
    labels = []
    for supported in (weight >= MIN_SPECTRAL_NODE_WEIGHT, weight > 1e-9):
        tie, free = _tie_matrix(supported, [idx])
        labels.append(free[tie[idx].argmax(axis=1)])
    return labels[0], labels[1]


def _assert_rows_tied(rows: np.ndarray, groups: np.ndarray) -> None:
    for label in np.unique(groups):
        members = rows[groups == label]
        np.testing.assert_allclose(members, np.broadcast_to(members[0], members.shape), atol=1e-12)


def test_ties_crossing_one_metre_inwards_stay_equal_and_monotone():
    # Regression: the 1 m node tied inward to the supported 0.5 m node was re-tied
    # after the monotone step, which made the kernel rise beyond 1 m and let model
    # construction break the ties again (spectra and dose).
    angles = np.linspace(0, 2 * np.pi, 8, endpoint=False)
    radii = [0.5, 2.0, 20.0, 25.0, 30.0]
    e = np.array([r * np.cos(a) for r in radii for a in angles])
    n = np.array([r * np.sin(a) for r in radii for a in angles])
    kernel_nodes = np.zeros(len(NODES_M))
    kernel_nodes[NODES_M == 0.5], kernel_nodes[NODES_M == 2.0], kernel_nodes[NODES_M == 20.0] = 1.0, 10.0, 1.0
    profile = radial_basis(np.hypot(e, n)) @ kernel_nodes
    dataset = Dataset(e=e, n=n, z=np.full(len(e), 1.05), h10_sv_h=(0.1 + profile / 50) * 1e-6,
                      spectra=10.0 + np.outer(profile, [1.0, 1.0]), raster=None, sha256="")  # fmt: skip
    source = [PlacedSource("Cs-137", 0.0, 0.0)]
    nuclides, spec_coef, dose_coef = fit_kernels(dataset, source)
    spec_groups, dose_groups = _fit_tie_groups(dataset, source)
    one_metre = int(np.argmax(NODES_M == 1.0))
    assert NODES_M[spec_groups[one_metre] - 1] == 0.5  # The 1 m node is tied inward across 1 m.
    block = slice(1, 1 + len(NODES_M))
    model = model_from_coefficients(nuclides, spec_coef, dose_coef, 1, 0.0)
    far = NODES_M >= MONOTONE_FROM_M
    for fitted, final, groups in (
        (spec_coef[block], model.spectrum_kernels["Cs-137"], spec_groups),
        (dose_coef[block], model.dose_kernels["Cs-137"], dose_groups),
    ):
        _assert_rows_tied(fitted, groups)
        totals = fitted.sum(axis=1) if fitted.ndim == 2 else fitted
        assert (np.diff(totals[far]) <= 1e-9).all()
        np.testing.assert_allclose(final, fitted, atol=1e-12)  # Model construction keeps the ties.


def test_empty_bands_do_not_split_tie_groups():
    # Regression: in a band without positive channels, each tied node borrowed the
    # channel pattern of its own nearest node, so tied nodes got different shapes.
    angles = np.linspace(0, 2 * np.pi, 8, endpoint=False)
    radii = [0.5, 2.0, 4.0, 20.0, 25.0, 30.0]
    e = np.array([r * np.cos(a) for r in radii for a in angles])
    n = np.array([r * np.sin(a) for r in radii for a in angles])
    r = np.hypot(e, n)
    spectra = np.zeros((len(e), 1024))
    spectra[:, :16] = 100.0
    spectra[np.isclose(r, 0.5), :8] += 10.0
    spectra[np.isclose(r, 2.0), :16] -= 1.0
    spectra[np.isclose(r, 4.0), 8:16] += 10.0
    dataset = Dataset(e=e, n=n, z=np.full(len(e), 1.05), h10_sv_h=np.full(len(e), 1e-7), spectra=spectra,
                      raster=None, sha256="")  # fmt: skip
    source = [PlacedSource("Cs-137", 0.0, 0.0)]
    nuclides, spec_coef, dose_coef = fit_kernels(dataset, source)
    spec_groups, _ = _fit_tie_groups(dataset, source)
    two_metres = spec_groups == spec_groups[int(np.argmax(NODES_M == 2.0))]
    assert two_metres.sum() >= 3  # Several nodes share the 2 m node.
    _assert_rows_tied(spec_coef[1 : 1 + len(NODES_M)], spec_groups)
    model = model_from_coefficients(nuclides, spec_coef, dose_coef, 1, 0.0)
    _assert_rows_tied(model.spectrum_kernels["Cs-137"], spec_groups)


def test_grouped_monotone_keeps_random_ties_and_is_stable():
    rng = np.random.default_rng(5)
    nodes = len(NODES_M)
    for _ in range(300):
        cuts = np.sort(rng.choice(np.arange(1, nodes), size=rng.integers(1, nodes), replace=False))
        groups = np.searchsorted(cuts, np.arange(nodes), side="right")
        values = rng.normal(5, 4, size=(groups.max() + 1, MONOTONE_BAND_CHANNELS))
        values[rng.random(len(values)) < 0.3] *= -1  # Some groups with an entirely non-positive band.
        kernel = values[groups]  # Tie-consistent input.
        fixed = make_monotone(kernel, groups)
        assert (fixed >= 0).all() and _tie_groups_hold(fixed, groups)
        totals = fixed.sum(axis=1)
        assert (np.diff(totals[NODES_M >= MONOTONE_FROM_M]) <= 1e-9).all()
        np.testing.assert_allclose(make_monotone(fixed), fixed, atol=1e-9)  # Ungrouped pass changes nothing.
        dose = make_monotone(values[groups, 0], groups)
        assert _tie_groups_hold(dose, groups) and (np.diff(dose[NODES_M >= MONOTONE_FROM_M]) <= 1e-9).all()
        np.testing.assert_allclose(make_monotone(dose), dose, atol=1e-9)


def test_model_rejects_non_finite_background_dose(toy_model):
    with pytest.raises(SynthgenError, match="non-finite"):
        KernelModel(
            nuclides=toy_model.nuclides,
            background_spectrum=toy_model.background_spectrum,
            background_dose_usv_h=float("nan"),
            spectrum_kernels=toy_model.spectrum_kernels,
            dose_kernels=toy_model.dose_kernels,
            count_scale=6,
            dose_noise=0.04,
        )


def _model_kwargs(toy_model, **changes):
    kwargs = {
        "nuclides": toy_model.nuclides,
        "background_spectrum": toy_model.background_spectrum,
        "background_dose_usv_h": 0.12,
        "spectrum_kernels": toy_model.spectrum_kernels,
        "dose_kernels": toy_model.dose_kernels,
        "count_scale": 6,
        "dose_noise": 0.04,
    }
    kwargs.update(changes)
    return kwargs


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"nuclides": ("Co-60", "Cs-137", "Cs-137")}, "more than once"),
        ({"count_scale": True}, "count scale"),
        ({"count_scale": 2.0}, "count scale"),
        ({"background_dose_usv_h": -0.1}, "negative"),
        ({"background_spectrum": np.ones((2, 1024))}, "shapes"),
        ({"background_spectrum": np.ones(0)}, "shapes"),
        ({"background_spectrum": np.ones(1024, dtype=complex)}, "real numbers"),
        ({"background_spectrum": np.ones(1024, dtype=bool)}, "real numbers"),
        ({"background_spectrum": np.full(1024, -1.0)}, "negative"),
        ({"dose_kernels": {"Co-60": np.ones(len(NODES_M)), "Cs-137": np.ones(1)}}, "shapes"),
    ],
)
def test_model_rejects_inconsistent_contents(toy_model, change, message):
    with pytest.raises(SynthgenError, match=message):
        KernelModel(**_model_kwargs(toy_model, **change))


def test_model_rejects_kernels_that_would_broadcast(toy_model):
    # Regression: a (nodes, 1) spectral kernel broadcast over all channels instead of failing.
    kernels = dict(toy_model.spectrum_kernels, **{"Cs-137": np.ones((len(NODES_M), 1))})
    with pytest.raises(SynthgenError, match="shapes"):
        KernelModel(**_model_kwargs(toy_model, spectrum_kernels=kernels))


def _rewrite_model(path, **meta_changes):
    import json

    with np.load(path) as data:
        arrays = {k: data[k] for k in data.files}
    meta = json.loads(str(arrays.pop("meta")))
    meta.update(meta_changes)
    np.savez(path, meta=np.array(json.dumps(meta)), **arrays)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"count_scale": 6.5}, "not a valid"),
        ({"count_scale": "6"}, "not a valid"),
        ({"format_version": 1.0}, "version"),
    ],
)
def test_model_file_with_non_integer_meta_is_rejected(toy_model, tmp_path, change, message):
    path = tmp_path / "model.npz"
    toy_model.save(path)
    _rewrite_model(path, **change)
    with pytest.raises(SynthgenError, match=message):
        KernelModel.load(path)


def test_model_file_with_corrupt_compressed_member_fails_cleanly(toy_model, tmp_path):
    import zipfile

    path = tmp_path / "model.npz"
    toy_model.save(path)
    with np.load(path) as data:
        arrays = {k: data[k] for k in data.files}
    np.savez_compressed(path, **arrays)
    raw = bytearray(path.read_bytes())
    with zipfile.ZipFile(path) as archive:
        info = archive.getinfo("background_spectrum.npy")
    start = info.header_offset + 30 + len(info.filename) + len(info.extra)
    raw[start : start + 32] = b"\xff" * 32  # Invalid deflate data: zlib.error.
    path.write_bytes(bytes(raw))
    with pytest.raises(SynthgenError, match="not a valid synthgen model"):
        KernelModel.load(path)


def test_negative_fitted_background_dose_is_clamped():
    k = len(NODES_M)
    spec_coef = np.ones((1 + k, 4))
    dose_coef = np.concatenate([[-0.01], np.linspace(1, 0, k)])
    model = model_from_coefficients(("Cs-137",), spec_coef, dose_coef, 1, 0.0)
    assert model.background_dose_usv_h == 0.0


def test_dose_noise_ignores_zero_and_missing_values():
    from synthgen.geotiff import Raster, RasterTransform

    e, n = np.arange(4.0), np.zeros(4)
    raster = Raster(np.array([[1.1e-7, np.nan, 2e-7, 1e-7]]), RasterTransform(0.0, 0.0, 1.0, 1.0), None)
    csv = np.array([1e-7, 1e-7, 0.0, 1e-7])
    dataset = Dataset(e=e, n=n, z=np.ones(4), h10_sv_h=csv, spectra=np.ones((4, 2), int), raster=raster, sha256="")
    noise, method = estimate_dose_noise(dataset, np.ones(4))
    assert method == "csv_vs_geotiff"
    assert noise == pytest.approx(np.std([0.1, 0.0]) / np.sqrt(2))
    dataset.h10_sv_h = np.zeros(4)
    with pytest.raises(SynthgenError, match="dose noise"):
        estimate_dose_noise(dataset, np.ones(4))


def test_pearson_chi2_without_valid_channels_is_zero():
    assert pearson_chi2(np.ones((2, 3)), np.zeros((2, 3)), 1) == 0.0


def test_decreasing_fit_edge_cases():
    assert decreasing_fit(np.array([])).shape == (0,)
    with pytest.raises(ValueError, match="positive weights"):
        decreasing_fit(np.array([1.0, 2.0]), np.array([1.0, 0.0]))


def _ring_dataset():
    angles = np.linspace(0, 2 * np.pi, 8, endpoint=False)
    radii = [r for r in NODES_M if r >= 1] + [25.0, 30.0, 40.0]
    e = np.array([0.0, 0.5] + [r * np.cos(a) for r in radii for a in angles])
    n = np.array([0.0, 0.0] + [r * np.sin(a) for r in radii for a in angles])
    profile = radial_basis(np.hypot(e, n)) @ (100.0 / (1 + np.maximum(NODES_M, 1.0) ** 2))
    spectra = 10.0 + np.outer(profile, [1.0, 2.0, 3.0, 4.0])
    dose = 0.1 + profile / 50
    return Dataset(e=e, n=n, z=np.full(len(e), 1.05), h10_sv_h=dose * 1e-6, spectra=spectra, raster=None, sha256="")


def test_fit_support_does_not_depend_on_source_strength():
    # Regression: node support summed strength-weighted basis values, so a weaker
    # reference source left every spectral node "unsupported".
    dataset = _ring_dataset()
    _, unit_spec, unit_dose = fit_kernels(dataset, [PlacedSource("Cs-137", 0.0, 0.0)])
    _, weak_spec, weak_dose = fit_kernels(dataset, [PlacedSource("Cs-137", 0.0, 0.0, strength=0.1)])
    np.testing.assert_allclose(weak_spec[1:], 10 * unit_spec[1:], rtol=1e-6)
    np.testing.assert_allclose(weak_dose[1:], 10 * unit_dose[1:], rtol=1e-6)


@pytest.mark.parametrize("strength", [0.0, -1.0, float("nan")])
def test_fit_rejects_non_positive_strength(strength):
    with pytest.raises(SynthgenError, match="strengths must be positive"):
        fit_kernels(_ring_dataset(), [PlacedSource("Cs-137", 0.0, 0.0, strength=strength)])
