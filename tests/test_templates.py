import json

import numpy as np
import pytest

from synthgen.generation import generate
from synthgen.model import LIVE_TIME_S, NODES_M, KernelModel
from synthgen.scene import parse_scene
from synthgen.templates import (
    TEMPLATE_LINES,
    add_template_nuclides,
    compton_edge_kev,
    continuum_shape,
    fwhm_kev,
    gaussian_peak,
)

ENERGY_KEV = 3 * np.arange(1024) + 1.5


def _window(kernel_row: np.ndarray, low: float, high: float) -> float:
    return float(kernel_row[(ENERGY_KEV > low) & (ENERGY_KEV < high)].sum())


def test_gaussian_peak_has_unit_area_and_detector_width():
    peak = gaussian_peak(1024, 316.5)
    assert peak.sum() == pytest.approx(1.0, abs=1e-9)
    centroid = (peak * ENERGY_KEV).sum()
    assert centroid == pytest.approx(316.5, abs=0.5)
    sd = np.sqrt((peak * (ENERGY_KEV - centroid) ** 2).sum())
    assert 2.355 * sd == pytest.approx(fwhm_kev(316.5), rel=0.03)
    assert fwhm_kev(661.66) / 661.66 == pytest.approx(0.067)


def test_continuum_ends_below_the_line_and_keeps_the_compton_edge(toy_model):
    shape = continuum_shape(toy_model.spectrum_kernels["Cs-137"].sum(axis=0), 316.5)
    assert shape.sum() == pytest.approx(1.0)
    assert (shape >= 0).all()
    assert shape[ENERGY_KEV >= 316.5].sum() == 0
    # The toy Cs-137 continuum is a step at 480 keV, just above its Compton edge (477 keV); mapped to the line it
    # must step down at the Compton edge of 316.5 keV (161 keV).
    edge = compton_edge_kev(316.5)
    assert shape[(ENERGY_KEV > edge - 15) & (ENERGY_KEV < edge - 5)].min() > 10 * shape[ENERGY_KEV > edge + 10].max()


def test_templates_are_added_once_and_survive_save_and_load(toy_model, tmp_path):
    model = add_template_nuclides(toy_model)
    assert model.nuclides == ("Co-60", "Cs-137", "Co-57", "Ir-192")
    assert model.diagnostics["template_nuclides"] == ["Co-57", "Ir-192"]
    assert add_template_nuclides(model) is model
    path = tmp_path / "model.npz"
    model.save(path)
    loaded = KernelModel.load(path)
    assert loaded.nuclides == model.nuclides
    np.testing.assert_array_equal(loaded.spectrum_kernels["Ir-192"], model.spectrum_kernels["Ir-192"])
    assert loaded.diagnostics["template_nuclides"] == ["Co-57", "Ir-192"]


def test_templates_need_both_learned_point_and_disc_kernels(toy_model):
    only_cs = KernelModel(
        nuclides=("Cs-137",),
        background_spectrum=toy_model.background_spectrum,
        background_dose_usv_h=0.1,
        spectrum_kernels={"Cs-137": toy_model.spectrum_kernels["Cs-137"]},
        dose_kernels={"Cs-137": toy_model.dose_kernels["Cs-137"]},
        count_scale=6,
        dose_noise=0.04,
    )
    assert add_template_nuclides(only_cs) is only_cs


def test_template_lines_follow_yield_and_efficiency(reference_model):
    assert {"Co-57", "Ir-192"} <= set(reference_model.nuclides)
    ir = reference_model.spectrum_kernels["Ir-192"][0]
    co57 = reference_model.spectrum_kernels["Co-57"][0]
    # The 296-316 keV group dominates Ir-192 and its strongest peak sits at 316.5 keV.
    group = ir[(ENERGY_KEV > 250) & (ENERGY_KEV < 360)]
    assert ENERGY_KEV[(ENERGY_KEV > 250) & (ENERGY_KEV < 360)][np.argmax(group)] == pytest.approx(313, abs=6)
    assert _window(ir, 285, 333) > 2 * _window(ir, 440, 500) > 0
    assert _window(ir, 440, 500) > _window(ir, 380, 420)  # 468 keV peak above its valley
    peak_energy = ENERGY_KEV[np.argmax(np.where(ENERGY_KEV > 100, co57, 0))]
    assert peak_energy == pytest.approx(122, abs=3)
    assert co57[ENERGY_KEV > 200].sum() < 1e-6 * co57.sum()  # nothing above the lines but Gaussian tails
    for nuclide in TEMPLATE_LINES:
        kernel = reference_model.spectrum_kernels[nuclide]
        totals = kernel.sum(axis=1)
        assert (kernel >= 0).all() and (np.diff(totals) <= 1e-9 * totals[0]).all(), nuclide
        assert 0 < reference_model.dose_kernels[nuclide][0] < reference_model.dose_kernels["Co-60"][0]


def test_template_strength_one_is_far_above_the_detection_limit(reference_model):
    # Detection limits measured on injected peaks: about 5 cps (Ir-192 group) and 10 cps (Co-57) in the window.
    ir = reference_model.spectrum_kernels["Ir-192"][0]
    co57 = reference_model.spectrum_kernels["Co-57"][0]
    assert 15 < _window(ir, 285, 333) / LIVE_TIME_S < 60
    assert 15 < _window(co57, 108, 147) / LIVE_TIME_S < 60


def test_generates_template_sources_with_truth(toy_model, small_scene_raw, tmp_path):
    model = add_template_nuclides(toy_model)
    small_scene_raw["sources"] = [
        {"nuclide": "Ir-192", "x_m": 4, "y_m": 4},
        {"nuclide": "Co-57", "x_m": 15, "y_m": 8, "strength": 0.5},
    ]
    generate(parse_scene(small_scene_raw), model, tmp_path)
    truth = json.loads((tmp_path / "truth" / "truth.json").read_text())
    assert truth["nuclides_present"] == ["Co-57", "Ir-192"]
    assert truth["nuclides_absent"] == ["Co-60", "Cs-137"]
    assert (tmp_path / "truth" / "Ir-192_cps.tif").exists()
    assert len(NODES_M) == model.spectrum_kernels["Ir-192"].shape[0]
