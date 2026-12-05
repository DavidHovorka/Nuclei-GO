"""Stripping: removal of the Compton cross-talk of higher-energy nuclides from lower-energy windows (L2, L3).

A window net rate (:mod:`hotspots.spectra`) subtracts a straight continuum between two side bands. The Compton
continuum of a strong higher-energy source is curved (edges, backscatter, scatter in the ground), so a straight
line leaves a residual that follows that source: the Ir-192 window of the provided survey reads about -1 cps over
the whole Cs-137 field, and the Co-57 window shows light and dark blobs at the Cs-137 hot spots. The residual
follows the higher-energy source's own signal. The textbook stripping model is linear in it; on the provided data a
linear term alone over-subtracts at the hot spots (the scattered fraction of the spectrum falls towards the
source), so a quadratic term is added::

    raw_i(x) = true_i(x) + sum_j [k_ij * s_j(x) + q_ij * s_j(x) |s_j(x)| / m_j] + offset_i

where ``s_j`` is the net rate of a higher-energy nuclide ``j`` and ``m_j`` its largest absolute value (so ``q_ij``
is the extra cross-talk at the strongest node, in cps per cps). The coefficients are fitted on the survey itself,
because the continuum shape depends on the detector, the source geometry and the scattering environment, which a
fixed table would not know:

1. Nuclides are processed from the highest window energy down; each one uses the already stripped rates of the
   higher ones as regressors, so a chain (Co-60 into Cs-137 into Ir-192) is removed once and not twice.
2. A higher-energy nuclide is used as a regressor only when its smoothed map, after its own stripping, reaches
   ``stripping.min_source_z`` standard deviations (:func:`hotspots.verdicts.excess_map`); a noise-only regressor
   would only add noise, and testing the stripped map keeps pure cross-talk from qualifying. A nuclide whose own
   map peak reaches ``SELF_STRONG_FRACTION`` (10 %) of a regressor's peak is not stripped at all: such a field
   overlaps the regressors over large areas, so the fit cannot separate it from cross-talk (on the provided data
   it would remove 7 x the Co-60 rate from the Cs-137 window), and cross-talk of about 1 % is negligible to it.
3. **Protected sources.** Before the fit, maxima of the unstripped map of ``i`` at ``SOURCE_MASK_Z`` or more are
   tested spectrally (the spectral test of the verdict); a confirmed one is a real source and its area is left out
   of the fit, even when it sits exactly on a strong regressor with the same spatial profile, where no regression
   could separate it from cross-talk. Cross-talk maxima fail the spectral test and stay in. When the protected
   nodes take away the strongest nodes of a regressor (the fit no longer reaches ``REGRESSOR_MIN_COVERAGE`` of its
   peak rate), that regressor is not used at all: the two fields cannot be separated, and leaving its cross-talk
   in (caught later by the spectral confirmation) is safer than fitting the real source away.
4. ``k_ij``, ``q_ij`` and the offset come from a robust weighted least-squares fit over the remaining nodes (iteratively
   reweighted with Tukey's biweight on residuals scaled by the counting uncertainty). A genuine source of nuclide
   ``i`` covers few nodes compared with the field of a strong ``j``, so its nodes get large residuals and low
   weights instead of being absorbed into the coefficients. A second fit leaves out the surroundings of every local
   excess of ``SOURCE_MASK_Z`` or more in the stripped map of the first fit (a broad source next to a regressor).
5. The stripped rate subtracts the fitted cross-talk of every used ``j`` (computed from the already stripped
   ``s_j``); the offset is left in (the map baseline removes it). Its variance adds the squared local slope
   ``k_ij + 2 q_ij |s_j| / m_j`` times the variance of ``s_j`` (the windows use disjoint channels, so the terms
   are independent).

What remains are thin rings at the edges of extended sources, where the spectral shape changes with the geometry
rather than with the rate; the spectral confirmation of map islands (:mod:`hotspots.maps`) keeps them out of the
contours.

Stripping corrects the window maps (verdict map test and level 3 maps). The spectral test of the verdict fits peak
shapes on a polynomial continuum and does not use window rates, so it stays an independent check.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy.ndimage import binary_dilation, label, maximum_filter

from .config import Config, NuclideConfig
from .dataset import SurveyGrid
from .spectra import NetRate
from .verdicts import excess_map

BIWEIGHT_C = 4.685  # Tukey biweight tuning constant (95 % efficiency for Gaussian residuals)
MAX_ITERATIONS = 50
MIN_NODES = 20  # fewer usable nodes than this: no fit
# A nuclide whose own map peak reaches this fraction of the peak of a higher-energy regressor is a field of its own
# and is not stripped. Cross-talk into a window is about 1 % of the source rate on the provided data.
SELF_STRONG_FRACTION = 0.1
SOURCE_MASK_Z = 5.0  # second pass: nodes where the stripped map reaches this significance ...
SOURCE_MASK_M = 4.0  # ... are excluded together with this neighbourhood (metres)
MAX_PROTECTED_CANDIDATES = 10  # maxima of the unstripped map tested spectrally for protection
REGRESSOR_MIN_COVERAGE = 0.5  # fit nodes must reach this fraction of a source's peak rate for it to be used


@dataclass(frozen=True)
class StripCoefficient:
    source: str  # higher-energy nuclide whose cross-talk is removed
    k: float  # linear term: net cps in the target window per net cps in the source windows
    k_sigma: float
    q: float = 0.0  # quadratic term (cps per cps at the strongest source node)
    q_sigma: float = 0.0
    scale_cps: float = 1.0  # m_j, the largest absolute net rate of the source


@dataclass
class StrippingResult:
    """Stripped rates of every configured nuclide and the fitted coefficients per target nuclide."""

    rates: dict[str, NetRate]
    coefficients: dict[str, list[StripCoefficient]] = field(default_factory=dict)
    strong_sources: list[str] = field(default_factory=list)

    def details(self, name: str) -> list[dict[str, Any]]:
        """JSON-ready coefficients of nuclide ``name``."""
        return [
            {
                "source": c.source,
                "k": _round(c.k, 6),
                "k_sigma": _round(c.k_sigma, 6),
                "q": _round(c.q, 6),
                "q_sigma": _round(c.q_sigma, 6),
                "source_max_cps": _round(c.scale_cps, 3),
            }
            for c in self.coefficients.get(name, [])
        ]


def _round(value: float, digits: int) -> float | None:
    return round(float(value), digits) if math.isfinite(value) else None


def _peak_excess(grid: SurveyGrid, rate: NetRate, sigma_m: float) -> tuple[float, float]:
    """Largest smoothed excess over the map median (cps) and its significance (both NaN-safe, -inf if none)."""
    excess, sd, _ = excess_map(grid, rate, sigma_m)
    with np.errstate(invalid="ignore", divide="ignore"):
        z = excess / sd
    if not np.isfinite(z).any():
        return -math.inf, -math.inf
    return float(np.nanmax(excess)), float(np.nanmax(z))


def _basis(rate: np.ndarray, scale: float) -> tuple[np.ndarray, np.ndarray]:
    """Linear and signed quadratic regressor of a source rate (the quadratic one scaled to the rate at its peak)."""
    return rate, rate * np.abs(rate) / scale


def window_energy_kev(nuclide: NuclideConfig) -> float:
    """Highest peak energy of the nuclide's windows; the processing order of the stripping."""
    return max(w.peak[1] for w in nuclide.windows)


def _weighted_solve(design: np.ndarray, y: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """Weighted least squares through the (small) normal equations, with lstsq as the fallback."""
    a = design * weights[:, None]
    try:
        return np.linalg.solve(design.T @ a, a.T @ y)
    except np.linalg.LinAlgError:
        sw = np.sqrt(weights)
        return np.linalg.lstsq(design * sw[:, None], y * sw, rcond=None)[0]


def robust_fit(y: np.ndarray, sigma: np.ndarray, regressors: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    """Robust weighted fit ``y ~ c + regressors @ k``; returns ``(coefficients, standard errors)`` with the
    intercept first, or ``None`` when there are too few usable points.

    The regressors are standardised internally (their rates span several orders of magnitude), so the small
    normal equations stay well conditioned; the returned values refer to the original regressors.
    """
    n = y.size
    raw_design = np.column_stack([np.ones(n), regressors])
    if n < max(MIN_NODES, 2 * raw_design.shape[1]):
        return None
    spread = raw_design.std(axis=0)
    spread[0] = 1.0
    spread[spread == 0] = 1.0
    design = raw_design / spread
    base = 1.0 / np.maximum(sigma, np.median(sigma[sigma > 0]) if (sigma > 0).any() else 1.0) ** 2
    weights = base.copy()
    beta = np.zeros(design.shape[1])
    for _ in range(MAX_ITERATIONS):
        new_beta = _weighted_solve(design, y, weights)
        residual = (y - design @ new_beta) * np.sqrt(base)
        scale = 1.4826 * float(np.median(np.abs(residual - np.median(residual))))
        if not scale > 0:
            beta = new_beta
            break
        u = residual / (BIWEIGHT_C * scale)
        weights = base * np.where(np.abs(u) < 1, (1 - u**2) ** 2, 0.0)
        converged = np.allclose(new_beta, beta, rtol=1e-6, atol=1e-9 * scale)
        beta = new_beta
        if converged:
            break
    used = weights > 0
    if used.sum() <= design.shape[1]:
        return None
    w = weights[used]
    residual = y[used] - design[used] @ beta
    dof = max(int(used.sum()) - design.shape[1], 1)
    try:
        cov = np.linalg.inv(design[used].T @ (design[used] * w[:, None])) * float(w @ residual**2) / dof
    except np.linalg.LinAlgError:
        return None
    return beta / spread, np.sqrt(np.clip(np.diag(cov), 0.0, None)) / spread


def _dilate(mask: np.ndarray, grid: SurveyGrid, metres: float) -> np.ndarray:
    east, north = grid.step_m
    reach = (max(1, math.ceil(metres / north)), max(1, math.ceil(metres / east)))
    return binary_dilation(mask, structure=np.ones((2 * reach[0] + 1, 2 * reach[1] + 1), dtype=bool))


def protected_sources(
    grid: SurveyGrid, rate: NetRate, sigma_m: float, confirm: Callable[[tuple[int, int]], float], min_z: float
) -> np.ndarray:
    """Nodes around spectrally confirmed maxima of the unstripped map (see the module docstring, step 3).

    A maximum of at least ``SOURCE_MASK_Z`` whose spectrum shows the nuclide's photopeaks (``confirm`` returns at
    least ``min_z``) is a real source, also when it sits exactly on a strong regressor and has the same spatial
    profile; its area (connected nodes at half its significance, at least 3 sigma) plus ``SOURCE_MASK_M`` is kept
    out of the fit. A maximum made by cross-talk fails the spectral test and is not protected.
    """
    excess, sd, _ = excess_map(grid, rate, sigma_m)
    with np.errstate(invalid="ignore", divide="ignore"):
        z = np.nan_to_num(excess / sd, nan=-np.inf)
    east, north = grid.step_m
    radius = (max(1, math.ceil(2 * sigma_m / north)), max(1, math.ceil(2 * sigma_m / east)))
    size = (2 * radius[0] + 1, 2 * radius[1] + 1)
    maxima = (z == maximum_filter(z, size=size, mode="constant", cval=-np.inf)) & (z >= SOURCE_MASK_Z)
    rows, cols = np.nonzero(maxima)
    protected = np.zeros(grid.shape, dtype=bool)
    for i in np.argsort(-z[rows, cols], kind="stable")[:MAX_PROTECTED_CANDIDATES]:
        node = (int(rows[i]), int(cols[i]))
        if protected[node] or not confirm(node) >= min_z:
            continue
        labels, _ = label(z >= max(3.0, 0.5 * float(z[node])), structure=np.ones((3, 3), dtype=int))
        protected |= labels == labels[node]
    return _dilate(protected, grid, SOURCE_MASK_M) if protected.any() else protected


def _fit(
    target: NetRate, regressors: np.ndarray, keep: np.ndarray, sources: list[str], stripped: dict[str, NetRate]
) -> tuple[np.ndarray, np.ndarray] | None:
    """Robust fit on the ``keep`` nodes. A source whose strongest nodes are not among them (the fit nodes do not
    reach ``REGRESSOR_MIN_COVERAGE`` of its peak rate, because a confirmed source of the target is protected there)
    is left out entirely (coefficients fixed at 0): there its field and the target source cannot be separated, and
    stripping it would remove the real source. Its cross-talk stays in the map, where the spectral confirmation
    of the verdict and of the map islands keeps it from becoming a false detection."""
    columns = list(range(regressors.shape[-1]))
    for index, name in enumerate(sources):
        rate = np.abs(stripped[name].cps)
        reached = float(np.nanmax(np.where(keep, rate, np.nan))) if keep.any() else 0.0
        if not reached >= REGRESSOR_MIN_COVERAGE * float(np.nanmax(rate)):
            columns.remove(2 * index)
            columns.remove(2 * index + 1)
    if not columns:
        return None
    fitted = robust_fit(target.cps[keep], target.sigma_cps[keep], regressors[keep][:, columns])
    if fitted is None:
        return None
    beta = np.zeros(regressors.shape[-1] + 1)
    errors = np.zeros(regressors.shape[-1] + 1)
    beta[[0, *(c + 1 for c in columns)]] = fitted[0]
    errors[[0, *(c + 1 for c in columns)]] = fitted[1]
    return beta, errors


def strip_rates(
    grid: SurveyGrid,
    config: Config,
    raw: dict[str, NetRate],
    confirm: Callable[[str, tuple[int, int]], float] | None = None,
) -> StrippingResult:
    """Stripped net rates of all configured nuclides (unchanged copies when stripping is disabled).

    ``confirm(name, node)`` is the spectral significance of nuclide ``name`` at a node (the spectral test of the
    verdict); with it, spectrally confirmed sources are protected from the fit (module docstring, step 3).
    The strong sources are determined in every case, also with a single configured nuclide or with stripping
    disabled: the unexplained-peak scan (:mod:`hotspots.anomalies`) models its bands with them.
    """
    sigma_m = config.spectra.detection_smoothing_sigma_m
    order = sorted(config.nuclides, key=window_energy_kev, reverse=True)
    stripped: dict[str, NetRate] = {}
    coefficients: dict[str, list[StripCoefficient]] = {}
    strong: list[str] = []
    peaks: dict[str, float] = {}  # largest smoothed excess of each strong nuclide (after its own stripping)
    scales: dict[str, float] = {}  # m_j: largest absolute net rate of each strong nuclide
    for nuclide in order:
        target = raw[nuclide.name]
        sources = [s for s in strong if window_energy_kev(config.nuclide(s)) > window_energy_kev(nuclide)]
        fitted = None
        if (
            config.stripping.enabled
            and sources
            and _peak_excess(grid, target, sigma_m)[0] < SELF_STRONG_FRACTION * max(peaks[s] for s in sources)
        ):
            regressors = np.stack([column for s in sources for column in _basis(stripped[s].cps, scales[s])], axis=-1)
            usable = np.isfinite(target.cps) & np.isfinite(target.sigma_cps) & np.isfinite(regressors).all(axis=-1)
            if confirm is not None:
                name = nuclide.name
                protected = protected_sources(
                    grid, target, sigma_m, lambda node, name=name: confirm(name, node), config.spectra.detection_z
                )
                usable = usable & ~protected
            fitted = _fit(target, regressors, usable, sources, stripped)
            if fitted is not None:
                # Second pass without the nodes around a significant local excess of the stripped map: a real
                # source of this nuclide close to a strong regressor correlates with it and would otherwise be
                # partly absorbed into the coefficients.
                trial = target.cps - regressors @ fitted[0][1:]
                excess, sd, _ = excess_map(grid, NetRate(trial, target.sigma_cps), sigma_m)
                with np.errstate(invalid="ignore"):
                    source = np.nan_to_num(excess / sd, nan=0.0) >= SOURCE_MASK_Z
                if source.any():
                    refit = _fit(target, regressors, usable & ~_dilate(source, grid, SOURCE_MASK_M), sources, stripped)
                    if refit is not None:
                        fitted = refit
        if fitted is None:
            stripped[nuclide.name] = target
        else:
            beta, errors = fitted
            cps = target.cps.copy()
            variance = target.sigma_cps**2
            coefficients[nuclide.name] = []
            for index, source in enumerate(sources):
                x, scale = stripped[source].cps, scales[source]
                k, q = float(beta[2 * index + 1]), float(beta[2 * index + 2])
                linear, quadratic = _basis(x, scale)
                cps = cps - k * linear - q * quadratic
                slope = k + 2 * q * np.abs(x) / scale
                variance = variance + slope**2 * stripped[source].sigma_cps ** 2
                coefficients[nuclide.name].append(
                    StripCoefficient(source, k, float(errors[2 * index + 1]), q, float(errors[2 * index + 2]), scale)
                )
            stripped[nuclide.name] = NetRate(cps=cps, sigma_cps=np.sqrt(variance))
        peak, z = _peak_excess(grid, stripped[nuclide.name], sigma_m)
        if z >= config.stripping.min_source_z:
            strong.append(nuclide.name)
            peaks[nuclide.name] = peak
            finite = np.abs(stripped[nuclide.name].cps[np.isfinite(stripped[nuclide.name].cps)])
            scales[nuclide.name] = float(finite.max()) if finite.size and finite.max() > 0 else 1.0
    rates = {n.name: stripped[n.name] for n in config.nuclides}
    return StrippingResult(rates=rates, coefficients=coefficients, strong_sources=strong)
