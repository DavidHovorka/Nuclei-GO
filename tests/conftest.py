from pathlib import Path

import numpy as np
import pytest

from synthgen.cli import DEFAULT_REFERENCE, load_reference_config
from synthgen.dataset import load_dataset
from synthgen.model import NODES_M, KernelModel, learn_model
from synthgen.scene import parse_scene

REPO_ROOT = Path(__file__).resolve().parents[1]
REFERENCE_ORIGIN = {"e": 458128.0275, "n": 5549483.632}
N_CHANNELS = 1024
ENERGY_KEV = 3 * np.arange(N_CHANNELS) + 1.5


def _peak(center_kev: float, fwhm_kev: float) -> np.ndarray:
    return np.exp(-0.5 * ((ENERGY_KEV - center_kev) / (fwhm_kev / 2.355)) ** 2)


@pytest.fixture(scope="session")
def toy_model() -> KernelModel:
    """Small hand-built model with physically shaped kernels; no reference data needed."""
    falloff = 1.0 / (NODES_M**2 + 1.5**2)
    background = 40 * np.exp(-ENERGY_KEV / 400) + 5 * _peak(1460, 65)
    background[ENERGY_KEV > 1700] = 0.0  # Mimic the always-empty high-energy channels.
    cs_shape = 30 * _peak(662, 45) + 8 * (ENERGY_KEV < 480)
    co_shape = 10 * _peak(1173, 58) + 9 * _peak(1332, 66) + 4 * (ENERGY_KEV < 1100)
    return KernelModel(
        nuclides=("Co-60", "Cs-137"),
        background_spectrum=background,
        background_dose_usv_h=0.12,
        spectrum_kernels={"Co-60": np.outer(falloff, co_shape), "Cs-137": np.outer(falloff, cs_shape)},
        dose_kernels={"Co-60": 20 * falloff, "Cs-137": 5 * falloff},
        count_scale=6,
        dose_noise=0.04,
        reference_sha256="toy",
    )


@pytest.fixture
def small_scene_raw() -> dict:
    return {
        "seed": 11,
        "origin": dict(REFERENCE_ORIGIN),
        "size_m": [20, 12],
        "step_m": 1,
        "sources": [
            {"nuclide": "Cs-137", "x_m": 5, "y_m": 6},
            {"nuclide": "Co-60", "x_m": 15, "y_m": 4, "strength": 2.0},
        ],
    }


@pytest.fixture
def small_scene(small_scene_raw):
    return parse_scene(small_scene_raw, name="small")


@pytest.fixture(scope="session")
def reference():
    dataset_path, sources = load_reference_config(DEFAULT_REFERENCE)
    if not dataset_path.exists():
        pytest.skip("Reference dataset is not available.")
    return load_dataset(dataset_path), sources


@pytest.fixture(scope="session")
def reference_model(reference) -> KernelModel:
    dataset, sources = reference
    return learn_model(dataset, sources)


@pytest.fixture
def survey():
    from survey_helpers import survey_frame

    return survey_frame()
