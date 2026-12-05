"""Synthetic checks for the research model, separate from the Swift application."""

import importlib.util
import subprocess
import sys
import warnings
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "docs/research/sim-fuze-polohy/sim.py"


@pytest.fixture(scope="module")
def model():
    spec = importlib.util.spec_from_file_location("fusion_research", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    yield module
    del sys.modules[spec.name]


def test_seed_reproduces_sensor_samples(model):
    first = model.simulate(model.Scenario(walls=False), 71)
    repeated = model.simulate(model.Scenario(walls=False), 71)
    other = model.simulate(model.Scenario(walls=False), 72)
    for key in ("p_v", "gps", "theta_c", "valid", "seg"):
        np.testing.assert_array_equal(first[key], repeated[key])
    assert not np.array_equal(first["gps"], other["gps"])
    assert first["wall_obs"] == []


def test_exact_sensors_produce_zero_overlay_error(model):
    scenario = model.Scenario(
        gps_gm_sigma=0,
        gps_white=0,
        cmp_bias_sigma=0,
        cmp_gm_sigma=0,
        cmp_white=0,
        vio_yaw_rw=0,
        vio_scale_sigma=0,
        vio_pos_rw=0,
        walls=False,
    )
    data = model.simulate(scenario, 73)
    yaw, offset = model.m_naive_each(data)
    near, far = model.errors_at(data, yaw, offset, data["idx1"])
    np.testing.assert_allclose(near, 0, atol=1e-10)
    np.testing.assert_allclose(far, 0, atol=1e-10)


def test_session_reset_marks_outage_and_restarts_ar_coordinates(model):
    scenario = replace(model.scenarios()[1], walls=False)
    data = model.simulate(scenario, 74)
    start = int(scenario.reset_at / model.DT)
    end = start + int(scenario.reset_outage / model.DT)
    assert not data["valid"][start:end].any()
    assert data["valid"][end]
    np.testing.assert_array_equal(data["p_v"][end], [0, 0])
    assert data["seg"][end] == data["seg"][start - 1] + 1
    yaw, offset = model.m_ekf(data)
    epochs = data["idx1"]
    outage = ~data["valid"][epochs]
    assert np.isnan(yaw[outage]).all()
    assert np.isfinite(yaw[~outage]).all()
    assert np.isfinite(offset[~outage]).all()


def test_filter_preserves_covariance_and_rejects_an_outlier(model):
    filter_ = model.EKF()
    filter_.init(0.3, np.array([2.0, 3.0]), 3)
    for _ in range(100):
        filter_.predict(np.array([0.1, 0.2]), 0.1)
        filter_.update_gps(filter_.x[1:3] + filter_.x[3:5], 3)
        filter_.update_compass(0.3)
        np.testing.assert_allclose(filter_.P, filter_.P.T, atol=1e-10)
        assert np.linalg.eigvalsh(filter_.P).min() >= -1e-10
    state, covariance = filter_.x.copy(), filter_.P.copy()
    assert not filter_.update_gps(np.array([1e6, -1e6]), 1)
    np.testing.assert_array_equal(filter_.x, state)
    np.testing.assert_array_equal(filter_.P, covariance)


def test_plot_preserves_tracking_gaps_without_runtime_warnings(model, monkeypatch, tmp_path):
    monkeypatch.setenv("MPLCONFIGDIR", str(tmp_path / "matplotlib"))
    monkeypatch.setattr(model, "N1", 3)
    values = np.array([[np.nan, 1.0, np.nan]])
    aggregate = {"synthetic": {"A1 naive anchor once": {"eu": values, "e50": values}}}
    image = tmp_path / "gaps.png"
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        model.plot(aggregate, image)
    assert image.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


@pytest.mark.parametrize("arguments", [["--runs", "0"], ["--workers", "-1"], ["--unknown", "private-value"]])
def test_cli_rejects_invalid_arguments_without_echoing_values(arguments, tmp_path):
    result = subprocess.run([sys.executable, str(SCRIPT), *arguments], cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 2
    assert result.stderr == "Invalid simulation arguments. See --help.\n"
    assert list(tmp_path.iterdir()) == []


def test_trailing_median_keeps_unavailable_samples_as_gaps(model):
    values = np.array([1.0, 2.0, 3.0, np.nan, np.nan, 10.0, 11.0])
    smoothed = model.trailing_median(values, 2)
    np.testing.assert_array_equal(np.isnan(smoothed), np.isnan(values))
    np.testing.assert_allclose(smoothed[[0, 1, 2, 5, 6]], [1.0, 1.5, 2.0, 10.0, 10.5])
