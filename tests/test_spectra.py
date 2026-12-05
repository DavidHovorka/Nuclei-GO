import numpy as np
import pytest

from hotspots.config import ConfigError, EnergyWindow, NuclideConfig, SpectrumConfig
from hotspots.dataset import SurveyGrid
from hotspots.spectra import (
    band_counts,
    channel_centres_kev,
    channel_edges_kev,
    fwhm_kev,
    net_rate,
    nuclide_net_rate,
    window_net,
    window_weights,
)

SPEC = SpectrumConfig()  # 3 keV channels from 0 keV, 180 s
EDGES = channel_edges_kev(1024, SPEC)


def test_energy_axis_follows_the_calibration():
    assert EDGES[0] == 0 and EDGES[1] == 3 and EDGES[-1] == 3072
    shifted = channel_edges_kev(4, SpectrumConfig(channel_width_kev=2.5, offset_kev=-1.0))
    np.testing.assert_allclose(shifted, [-1.0, 1.5, 4.0, 6.5, 9.0])
    np.testing.assert_allclose(channel_centres_kev(2, SPEC), [1.5, 4.5])


def test_fwhm_scales_with_sqrt_energy():
    assert fwhm_kev(662.0, 0.07) == pytest.approx(46.34)
    assert fwhm_kev(4 * 662.0, 0.07) == pytest.approx(2 * 46.34)
    np.testing.assert_allclose(fwhm_kev(np.array([0.0, 662.0]), 0.1), [0.0, 66.2])


def test_band_counts_use_only_whole_channels():
    counts = np.arange(1024.0)
    total, n = band_counts(counts, EDGES, 6.0, 15.0)  # channels 2, 3, 4 (6-9, 9-12, 12-15)
    assert n == 3 and total == 2 + 3 + 4
    total, n = band_counts(counts, EDGES, 7.0, 15.0)  # the channel 6-9 keV is only partly inside
    assert n == 2 and total == 3 + 4


def _textbook(counts, window):
    """Net counts and variance of one window with separate bands (formula from the comparison review)."""
    p, n_p = band_counts(counts, EDGES, *window.peak)
    lc, n_l = band_counts(counts, EDGES, *window.left)
    r, n_r = band_counts(counts, EDGES, *window.right)
    cp, cl, cr = (sum(x) / 2 for x in (window.peak, window.left, window.right))
    wl = (cr - cp) / (cr - cl)
    wr = 1 - wl
    net = p - n_p * (wl * lc / n_l + wr * r / n_r)
    var = p + (n_p * wl / n_l) ** 2 * lc + (n_p * wr / n_r) ** 2 * r
    return net, var


def test_weights_reproduce_the_textbook_formula_with_asymmetric_bands():
    rng = np.random.default_rng(1)
    counts = rng.integers(0, 500, size=(5, 1024)).astype(float)
    window = EnergyWindow(peak=(615, 711), left=(510, 546), right=(729, 765))
    result = window_net(counts, EDGES, [window], count_quantum=6)
    net, var = _textbook(counts, window)
    np.testing.assert_allclose(result.net, net)
    np.testing.assert_allclose(result.sigma, np.sqrt(6 * var))


def _spectrum(peak_area=2000.0, centre=661.7, fwhm=46.3):
    """Expected counts: a linear continuum plus a Gaussian peak."""
    from scipy.stats import norm

    lo, hi = EDGES[:-1], EDGES[1:]
    continuum = np.clip(400.0 - 0.3 * (lo + 1.5), 0.0, None)
    sd = fwhm / 2.3548
    return continuum + peak_area * (norm.cdf(hi, centre, sd) - norm.cdf(lo, centre, sd))


def test_linear_continuum_is_removed_exactly():
    window = EnergyWindow(peak=(615, 711), left=(510, 546), right=(729, 765))
    expected = _spectrum(peak_area=0.0)
    assert window_net(expected, EDGES, [window]).net == pytest.approx(0.0, abs=1e-9)
    # Even when window boundaries do not fall on channel edges, using selected channel centres keeps subtraction exact.
    misaligned = EnergyWindow(peak=(616, 711), left=(511, 546), right=(729, 764))
    assert window_net(expected, EDGES, [misaligned]).net == pytest.approx(0.0, abs=1e-9)
    with_peak = _spectrum(peak_area=2000.0)
    inside = window_net(with_peak, EDGES, [window]).net
    assert 0.95 * 2000 < inside < 2000  # most of the peak area is inside +-1 FWHM; the bands see only its tails


@pytest.mark.parametrize("quantum", [1, 6])
def test_sigma_matches_monte_carlo_with_count_quantum(quantum):
    """Counts that are q times a Poisson variable (as in the provided data) have variance q * counts."""
    rng = np.random.default_rng(42)
    windows = [  # two windows sharing the valley band: the covariance must be included
        EnergyWindow(peak=(1110, 1236), left=(1059, 1110), right=(1239, 1269)),
        EnergyWindow(peak=(1269, 1395), left=(1239, 1269), right=(1527, 1587)),
    ]
    mean_counts = _spectrum(peak_area=3000.0, centre=1173.2, fwhm=61.6) + 60.0
    samples = quantum * rng.poisson(mean_counts / quantum, size=(20000, mean_counts.size))
    result = window_net(samples, EDGES, windows, count_quantum=quantum)
    empirical = result.net.std()
    predicted = np.sqrt(np.mean(result.sigma**2))
    assert predicted == pytest.approx(empirical, rel=0.03)
    # Treating the shared band as two independent bands would get the variance wrong.
    independent = sum(window_net(samples, EDGES, [w], count_quantum=quantum).sigma ** 2 for w in windows)
    assert np.sqrt(independent.mean()) != pytest.approx(empirical, rel=0.03)


def test_empty_band_names_the_key():
    window = EnergyWindow(peak=(615, 711), left=(600, 601), right=(729, 765))
    with pytest.raises(ConfigError, match=r"nuclides.Cs-137.windows\[0\].left"):
        window_weights(EDGES, [window], label="nuclides.Cs-137.windows")


def test_coincident_side_band_centres_raise_config_error():
    identical = EnergyWindow(peak=(615, 711), left=(510, 546), right=(510, 546))
    with pytest.raises(
        ConfigError, match=r"'nuclides\.Cs-137\.windows\[0\]' left and right side bands have the same centre"
    ):
        window_weights(EDGES, [identical], label="nuclides.Cs-137.windows")
    concentric = EnergyWindow(peak=(615, 711), left=(510, 546), right=(516, 540))
    with pytest.raises(ConfigError, match=r"'windows\[0\]' left and right side bands have the same centre"):
        window_weights(EDGES, [concentric])


def _grid(counts, valid=None):
    nrows, ncols, _ = counts.shape
    return SurveyGrid(
        easting=np.arange(ncols, dtype=float),
        northing=np.arange(nrows, dtype=float),
        height_m=np.ones((nrows, ncols)),
        dose_usv_h=np.ones((nrows, ncols)),
        counts=counts,
        valid=valid,
    )


def test_net_rate_is_per_second_and_nan_at_missing_nodes():
    rng = np.random.default_rng(3)
    expected = _spectrum(peak_area=9000.0)
    counts = 6 * rng.poisson(expected / 6, size=(3, 4, 1024))
    valid = np.ones((3, 4), dtype=bool)
    valid[1, 2] = False
    counts[1, 2] = 0
    grid = _grid(counts.astype(np.int64), valid)
    nuclide = NuclideConfig(
        name="Cs-137",
        present=None,
        lines_kev=(661.7,),
        windows=(EnergyWindow(peak=(615, 711), left=(510, 546), right=(729, 765)),),
    )
    rate = nuclide_net_rate(grid, nuclide, SPEC)
    assert np.isnan(rate.cps[1, 2]) and np.isnan(rate.sigma_cps[1, 2])
    measured = rate.cps[valid]
    assert measured.mean() == pytest.approx(window_net(expected, EDGES, nuclide.windows).net / 180, rel=0.02)
    assert np.all(rate.sigma_cps[valid] > 0)
    same = net_rate(grid, nuclide.windows, SPEC)
    np.testing.assert_array_equal(same.cps, rate.cps)
