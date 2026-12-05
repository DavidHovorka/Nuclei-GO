import numpy as np
import pytest

from hotspots.smoothing import smooth, smooth_variance


def test_zero_sigma_is_identity():
    values = np.arange(12.0).reshape(3, 4)
    assert smooth(values, 0, (1.0, 1.0)) is values
    assert smooth_variance(values, 0, (1.0, 1.0)) is values


def test_constant_field_with_gaps_stays_constant_and_gaps_stay_missing():
    values = np.full((20, 30), 7.0)
    values[5:9, 10:14] = np.nan
    out = smooth(values, 2.0, (1.0, 1.0))
    assert np.isnan(out[5:9, 10:14]).all()
    np.testing.assert_allclose(out[np.isfinite(values)], 7.0)  # also at the survey edges


def test_missing_nodes_do_not_pull_neighbours_down():
    values = np.ones((15, 15))
    values[7, 7] = np.nan
    zero_filled = np.where(np.isnan(values), 0.0, values)
    assert smooth(values, 1.5, (1.0, 1.0))[7, 8] == pytest.approx(1.0)
    assert smooth(zero_filled, 1.5, (1.0, 1.0))[7, 8] < 0.95


def test_sigma_is_in_metres_per_axis():
    """A 2 m east step and 0.5 m north step: the same sigma in metres spans different numbers of cells."""
    values = np.zeros((41, 41))
    values[20, 20] = 1.0
    out = smooth(values, 2.0, (2.0, 0.5))
    rows, cols = np.indices(out.shape)
    var_north = ((rows - 20) ** 2 * out).sum() / out.sum()
    var_east = ((cols - 20) ** 2 * out).sum() / out.sum()
    assert np.sqrt(var_north) == pytest.approx(4.0, rel=0.05)  # 2 m / 0.5 m
    assert np.sqrt(var_east) == pytest.approx(1.0, rel=0.05)  # 2 m / 2 m


def test_smoothed_variance_matches_monte_carlo():
    rng = np.random.default_rng(7)
    sigma = np.full((25, 25), 2.0)
    sigma[:, :5] = 0.5
    sigma[10, 10] = np.nan  # a missing node
    noise = rng.normal(size=(4000, 25, 25)) * np.nan_to_num(sigma)
    noise[:, 10, 10] = np.nan
    smoothed = np.stack([smooth(n, 1.5, (1.0, 1.0)) for n in noise])
    predicted = np.sqrt(smooth_variance(sigma**2, 1.5, (1.0, 1.0)))
    empirical = smoothed.std(axis=0)
    for node in [(12, 12), (0, 0), (10, 11), (12, 4), (24, 24)]:
        assert predicted[node] == pytest.approx(empirical[node], rel=0.05)
    assert np.isnan(predicted[10, 10])


@pytest.mark.parametrize("fn", [smooth, smooth_variance])
@pytest.mark.parametrize("sigma_m", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_sigma_raises(fn, sigma_m):
    values = np.ones((5, 5))
    with pytest.raises(ValueError, match="sigma_m"):
        fn(values, sigma_m, (1.0, 1.0))


@pytest.mark.parametrize("fn", [smooth, smooth_variance])
@pytest.mark.parametrize(
    "step_m",
    [
        (0.0, 1.0),
        (1.0, 0.0),
        (-1.0, 1.0),
        (1.0, -1.0),
        (float("nan"), 1.0),
        (1.0, float("nan")),
        (float("inf"), 1.0),
        (1.0, float("inf")),
    ],
)
def test_invalid_step_raises(fn, step_m):
    values = np.ones((5, 5))
    with pytest.raises(ValueError, match="step_m"):
        fn(values, 1.0, step_m)
    with pytest.raises(ValueError, match="step_m"):
        fn(values, 0.0, step_m)
