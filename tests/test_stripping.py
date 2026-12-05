import dataclasses
from pathlib import Path

import numpy as np
import pytest
from survey_helpers import ORIGIN

from hotspots.config import ConfigError, EnergyWindow, NuclideConfig, parse_config
from hotspots.dataset import SurveyGrid
from hotspots.spectra import NetRate
from hotspots.stripping import robust_fit, strip_rates

HIGH = NuclideConfig("Cs-137", None, (661.7,), (EnergyWindow(peak=(615, 711), left=(510, 546), right=(729, 765)),))
LOW = NuclideConfig("Ir-192", None, (316.5,), (EnergyWindow(peak=(285, 333), left=(255, 282), right=(336, 363)),))
NOISE = 0.3


def _grid(n=80) -> SurveyGrid:
    shape = (n, n)
    return SurveyGrid(
        easting=ORIGIN[0] + np.arange(n, dtype=float),
        northing=ORIGIN[1] + np.arange(n, dtype=float),
        height_m=np.full(shape, 1.05),
        dose_usv_h=np.full(shape, 0.1),
        counts=np.zeros((*shape, 1), dtype=np.int64),
    )


def _blob(grid, peak, centre, width):
    x = np.arange(grid.shape[1])[None, :]
    y = np.arange(grid.shape[0])[:, None]
    return peak * np.exp(-0.5 * ((x - centre[0]) ** 2 + (y - centre[1]) ** 2) / width**2)


def _config(**stripping):
    raw = {"input": {"csv": "a.csv"}, "spectra": {"detection_smoothing_sigma_m": 2}}
    if stripping:
        raw["stripping"] = stripping
    return dataclasses.replace(parse_config(raw, Path(".")), nuclides=(HIGH, LOW))


def _rates(grid, k=-0.01, q=0.004, low_source=0.0, seed=1):
    """A wide strong Cs-137 field and an Ir-192 window with quadratic cross-talk plus an optional Ir-192 source."""
    rng = np.random.default_rng(seed)
    high = _blob(grid, 3000.0, (30, 35), 12.0) + 5.0
    top = high.max()
    true_low = _blob(grid, low_source, (60, 60), 2.0)
    low = true_low + k * high + q * high * high / top - 1.0 + rng.normal(0, NOISE, grid.shape)
    sigma_high = np.sqrt(high / 30.0)
    rates = {
        "Cs-137": NetRate(high + rng.normal(0, 1, grid.shape) * sigma_high, sigma_high),
        "Ir-192": NetRate(low, np.full(grid.shape, NOISE)),
    }
    return rates, true_low


def test_quadratic_cross_talk_is_removed_and_coefficients_recovered():
    grid = _grid()
    rates, true_low = _rates(grid)
    result = strip_rates(grid, _config(), rates)
    assert result.strong_sources == ["Cs-137"]
    (coef,) = result.coefficients["Ir-192"]
    assert coef.source == "Cs-137"
    assert coef.k == pytest.approx(-0.01, abs=5e-4) and coef.q == pytest.approx(0.004, abs=1e-3)
    residual = result.rates["Ir-192"].cps - true_low
    assert abs(np.median(residual) + 1.0) < 0.05  # the offset stays for the map baseline
    assert np.std(residual) < 1.3 * NOISE  # cross-talk of up to -18 cps is gone
    assert np.ptp(rates["Ir-192"].cps) > 15
    # The strong field itself is never stripped.
    assert result.rates["Cs-137"] is rates["Cs-137"]
    assert "Cs-137" not in result.coefficients
    assert result.details("Ir-192")[0]["source"] == "Cs-137"


def test_localised_source_of_the_stripped_nuclide_survives():
    grid = _grid()
    rates, true_low = _rates(grid, low_source=8.0)
    stripped = strip_rates(grid, _config(), rates).rates["Ir-192"].cps
    clean = strip_rates(grid, _config(), _rates(grid, low_source=0.0)[0]).rates["Ir-192"].cps
    assert stripped[60, 60] - clean[60, 60] == pytest.approx(8.0, abs=1.0)


def test_weak_higher_energy_nuclide_is_not_used_and_disabled_stripping_is_identity():
    grid = _grid()
    rates, _ = _rates(grid)
    weak = {"Cs-137": NetRate(np.random.default_rng(3).normal(0, 1, grid.shape), np.ones(grid.shape))}
    result = strip_rates(grid, _config(), {**rates, **weak})
    assert "Cs-137" not in result.strong_sources and result.coefficients == {}
    off = strip_rates(grid, _config(enabled=False), rates)
    assert off.rates["Ir-192"] is rates["Ir-192"] and off.coefficients == {}


def test_robust_fit_ignores_outliers_and_refuses_tiny_samples():
    rng = np.random.default_rng(0)
    x = rng.uniform(0, 100, 500)
    y = 2.0 + 0.5 * x + rng.normal(0, 1, 500)
    y[:20] += 200  # a genuine source on a few nodes
    beta, errors = robust_fit(y, np.ones(500), x[:, None])
    assert beta == pytest.approx([2.0, 0.5], abs=0.1) and (errors > 0).all()
    assert robust_fit(y[:10], np.ones(10), x[:10, None]) is None


@pytest.mark.parametrize(
    ("stripping", "message"),
    [({"enabled": "yes"}, "stripping.enabled"), ({"min_source_z": 0}, "positive"), ({"x": 1}, "unknown key")],
)
def test_stripping_config_is_validated(stripping, message):
    with pytest.raises(ConfigError, match=message):
        parse_config({"input": {"csv": "a.csv"}, "stripping": stripping}, Path("."))
