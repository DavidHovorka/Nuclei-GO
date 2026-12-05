"""Per-nuclide presence verdicts (level 2) shared by the spectra, maps and export steps.

Contract (used by the pipeline through ``Context.verdicts``):

* :func:`compute_verdicts` returns one :class:`NuclideVerdict` for every nuclide in ``config.nuclides``, keyed by
  name, in configuration order.
* ``present`` from the configuration wins: ``present: true`` / ``false`` gives ``method == "config"``.
  ``present: auto`` gives ``method == "auto"`` and the detector decides.
* The detector always runs, also for configured nuclides, so ``score`` and ``details`` show what the automatic
  verdict would have been (``details["auto_present"]``).
* ``score`` is the detection statistic in standard deviations (``None`` when it cannot be computed, e.g. no
  measured nodes); the automatic verdict is ``score >= spectra.detection_z``. ``details`` is a flat-ish
  JSON-serialisable dict (no NaN or infinity) for nuclides.json.
* A verdict never suppresses a map: maps are written for every configured nuclide, with the verdict attached.

Detection method (:func:`detect`). A nuclide is reported present only when two largely independent kinds of
evidence agree at the same place, each at ``detection_z`` standard deviations or more:

1. **Map.** The net count rate map of the nuclide's windows is smoothed with a Gaussian of
   ``spectra.detection_smoothing_sigma_m`` (a matched filter for a compact source). Its significance is the excess
   over the map median (the windows have a constant offset from the curved natural continuum, e.g. -1.15 cps for
   Ir-192, so the reference is the median, not zero) divided by the propagated counting uncertainty of the smoothed
   value. Two corrections keep this honest: the uncertainty is scaled up when neighbouring nodes scatter more than
   the counting statistics predict (over-dispersion), and a systematic term ``CROSSTALK_FRACTION`` times the
   largest excess of any other nuclide at that node is added in quadrature, because pile-up and sum peaks of a very
   strong source (Cs-137 662 + 662 keV lands in the Co-60 window) produce a small excess with a peak-like shape.
2. **Spectrum.** At each of the strongest local maxima of the map, the spectra around it (weighted with the same
   Gaussian) are summed and the scaled sum of the "cold" spectra (the ``spectra.cold_quantile`` lowest dose
   points, away from the candidate) is subtracted, which removes the natural background including its lines. In
   this difference spectrum every line group of the nuclide is fitted with Gaussians of the detector resolution on
   a quadratic continuum (:mod:`hotspots.peakfit`); the continuum absorbs the curved Compton continuum of other
   sources, which is what makes rings and cross-talk appear in window maps. The spectral significance is the
   combined area over its uncertainty, but at most ``sqrt(n)`` times the weakest of ``n`` groups, so a nuclide
   with two lines (Co-60) needs both: a sum peak near 1332 keV alone does not count. The uncertainty of each area
   includes ``CONTINUUM_SYSTEMATIC`` (1 %) of the fitted continuum under the group: next to a very strong source
   (tens of metres around a Cs-137 hot spot) the polynomial reproduces that source's Compton continuum only to
   about that precision, and without the term its residual curvature passes as a 5 sigma Ir-192 or Co-57 peak.

The score of a candidate is the smaller of the two significances; the score of the nuclide is the best candidate.
Thresholds were checked on the provided data, on synthetic scenarios and on injected Co-57 and Ir-192 sources
(``docs/nuclides.md``): pure noise gives map maxima of about 3 to 4.5 standard deviations and spectral values up
to about 4 at those places, so requiring both to reach 5 leaves a margin.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np
from scipy.ndimage import maximum_filter

from .config import Config, NuclideConfig, SpectraConfig, SpectrumConfig
from .dataset import SurveyGrid
from .peakfit import NATURAL_LINES_KEV, PeakFit, fit_group, line_groups
from .smoothing import smooth, smooth_variance
from .spectra import NetRate, channel_edges_kev, nuclide_net_rate

DETECTOR = "map-and-spectrum-v1"
CROSSTALK_FRACTION = 1e-4  # systematic excess per unit excess of another nuclide at the same node
CONTINUUM_SYSTEMATIC = 0.01  # spectral test: shape uncertainty of the continuum under a line (see peakfit)
MAX_CANDIDATES = 5  # local maxima of the map that are tested spectrally
CANDIDATE_MIN_Z = 2.5  # local maxima below this are not tested (the best one always is)
WEIGHT_TRUNCATE = 3.0  # the spectral sum uses nodes within this many kernel sigmas of the candidate
COLD_EXCLUSION = 3.0  # cold nodes closer to the candidate than this many weight radii are not used as reference


@dataclass(frozen=True)
class NuclideVerdict:
    name: str
    present: bool
    method: Literal["config", "auto"]
    score: float | None  # detection statistic in standard deviations
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SpectralReference:
    """Data shared by the spectral tests of all nuclides on one grid."""

    edges_kev: np.ndarray  # channel edges
    cold: np.ndarray  # (nrows, ncols) bool, nodes whose summed spectrum is the background reference
    count_quantum: int
    known_lines_kev: tuple[float, ...]  # natural lines and the lines of all configured nuclides
    fwhm_662_rel: float
    live_time_s: float


def spectral_reference(
    grid: SurveyGrid,
    spectra: SpectraConfig,
    spectrum: SpectrumConfig,
    nuclides: tuple[NuclideConfig, ...] = (),
    dose_usv_h: np.ndarray | None = None,
) -> SpectralReference:
    dose_field = grid.dose_usv_h if dose_usv_h is None else dose_usv_h
    dose = np.where(grid.valid, dose_field, np.nan)
    finite = np.isfinite(dose)
    cold = np.zeros(grid.shape, dtype=bool)
    if finite.any():
        cold = finite & (dose <= np.quantile(dose[finite], spectra.cold_quantile))
    known = {e for lines in NATURAL_LINES_KEV.values() for e in lines}
    known |= {e for n in nuclides for e in n.lines_kev}
    return SpectralReference(
        edges_kev=channel_edges_kev(grid.n_channels, spectrum),
        cold=cold,
        count_quantum=grid.count_scale_factor(),
        known_lines_kev=tuple(sorted(known)),
        fwhm_662_rel=spectrum.fwhm_662_rel,
        live_time_s=spectrum.live_time_s,
    )


def _finite(value: float | None, digits: int = 3) -> float | None:
    if value is None:
        return None
    return round(float(value), digits) if math.isfinite(value) else None


def overdispersion(rate: NetRate) -> float:
    """Ratio of the observed to the predicted scatter of second differences between neighbouring nodes (at least 1).

    Second differences cancel both constant offsets and linear spatial gradients of smooth sources, and the median
    absolute deviation ignores the few points right on a sharp peak, so this tests the counting-statistics model
    itself without being inflated by a broad plume.
    """
    diffs = []
    for axis in (0, 1):
        a = np.moveaxis(rate.cps, axis, 0)
        s = np.moveaxis(rate.sigma_cps, axis, 0)
        if a.shape[0] < 3:
            continue
        with np.errstate(invalid="ignore", divide="ignore"):
            d2 = a[2:] - 2.0 * a[1:-1] + a[:-2]
            denom = np.sqrt(s[2:] ** 2 + 4.0 * s[1:-1] ** 2 + s[:-2] ** 2)
            diffs.append((d2 / denom).ravel())
    if not diffs:
        return 1.0
    d = np.concatenate(diffs)
    d = d[np.isfinite(d)]
    if d.size < 10:
        return 1.0
    return max(1.0, 1.4826 * float(np.median(np.abs(d - np.median(d)))))


def excess_map(grid: SurveyGrid, rate: NetRate, sigma_m: float) -> tuple[np.ndarray, np.ndarray, float]:
    """Smoothed net count rate minus its median, its standard deviation and the median (NaN: missing)."""
    smoothed = smooth(rate.cps, sigma_m, grid.step_m)
    sd = np.sqrt(smooth_variance(rate.sigma_cps**2, sigma_m, grid.step_m)) * overdispersion(rate)
    usable = np.isfinite(smoothed) & np.isfinite(sd) & (sd > 0)
    if not usable.any():
        nan = np.full(grid.shape, np.nan)
        return nan, nan, math.nan
    baseline = float(np.median(smoothed[usable]))
    return np.where(usable, smoothed - baseline, np.nan), np.where(usable, sd, np.nan), baseline


def _candidates(z: np.ndarray, radius_px: tuple[int, int]) -> list[tuple[int, int]]:
    filled = np.where(np.isfinite(z), z, -np.inf)
    size = (2 * radius_px[0] + 1, 2 * radius_px[1] + 1)
    peaks = (filled == maximum_filter(filled, size=size, mode="constant", cval=-np.inf)) & np.isfinite(z)
    rows, cols = np.nonzero(peaks)
    order = np.argsort(-filled[rows, cols], kind="stable")
    found = [(int(rows[i]), int(cols[i])) for i in order]
    selected: list[tuple[int, int]] = []
    for p in found:
        if selected and z[p] < CANDIDATE_MIN_Z:
            break
        if any(abs(p[0] - q[0]) <= radius_px[0] and abs(p[1] - q[1]) <= radius_px[1] for q in selected):
            continue
        selected.append(p)
        if len(selected) >= MAX_CANDIDATES:
            break
    return selected


def _weights(grid: SurveyGrid, node: tuple[int, int], sigma_m: float) -> tuple[np.ndarray, np.ndarray, float]:
    """Gaussian weights around ``node`` (0 at missing nodes), squared distances in m^2 and the weight sigma."""
    rows, cols = np.indices(grid.shape)
    east, north = grid.step_m
    dist2 = ((rows - node[0]) * north) ** 2 + ((cols - node[1]) * east) ** 2
    sigma = max(sigma_m, 0.5 * max(east, north))
    weights = np.exp(-0.5 * dist2 / sigma**2) * grid.valid * (dist2 <= (WEIGHT_TRUNCATE * sigma) ** 2)
    return weights, dist2, sigma


def difference_spectrum(
    grid: SurveyGrid, ref: SpectralReference, node: tuple[int, int], sigma_m: float
) -> tuple[np.ndarray, np.ndarray, float]:
    """Weighted sum of spectra around ``node`` minus the scaled cold reference, its variance and the weight sum."""
    weights, dist2, sigma = _weights(grid, node, sigma_m)
    used = weights > 0
    near = ref.cold & (dist2 > (COLD_EXCLUSION * WEIGHT_TRUNCATE * sigma) ** 2)
    if not near.any():  # tiny grids: fall back to every cold node except the candidate's own
        near = ref.cold & ~used
    if not near.any():
        near = ref.cold
    if not used.any() or not near.any():
        zeros = np.zeros(grid.n_channels, dtype=float)
        return zeros, zeros.copy(), 0.0
    spectra = grid.counts[used].astype(float)
    w = weights[used]
    cold = grid.counts[near].sum(axis=0).astype(float)
    scale = float(w.sum()) / int(near.sum())
    diff = w @ spectra - scale * cold
    variance = ref.count_quantum * ((w**2) @ spectra + scale**2 * cold)
    return diff, variance, float(w.sum())


def spectral_test(
    grid: SurveyGrid, nuclide: NuclideConfig, ref: SpectralReference, node: tuple[int, int], sigma_m: float
) -> tuple[float, list[PeakFit | None], float]:
    """Spectral significance of ``nuclide`` at ``node``, the fit of every line group and the weight sum."""
    groups = line_groups(nuclide, ref.fwhm_662_rel)
    diff, variance, weight_sum = difference_spectrum(grid, ref, node, sigma_m)
    if weight_sum <= 0:
        return math.nan, [None] * len(groups), 0.0
    fits = []
    for group in groups:
        nuisance = [e for e in ref.known_lines_kev if e not in group.lines_kev]
        fits.append(
            fit_group(
                diff,
                variance,
                ref.edges_kev,
                group,
                ref.fwhm_662_rel,
                nuisance,
                continuum_systematic=CONTINUUM_SYSTEMATIC,
            )
        )
    usable = [f for f in fits if f is not None and f.sigma > 0]
    if not usable:
        return math.nan, fits, weight_sum
    combined = sum(f.area for f in usable) / math.sqrt(sum(f.sigma**2 for f in usable))
    if len(fits) > len(usable):  # a group that cannot be fitted counts as missing
        return min(combined, 0.0), fits, weight_sum
    weakest = min(f.z for f in usable)
    return min(combined, math.sqrt(len(usable)) * weakest), fits, weight_sum


def detect(
    grid: SurveyGrid,
    nuclide: NuclideConfig,
    rate: NetRate,
    spectra: SpectraConfig,
    *,
    spectrum: SpectrumConfig | None = None,
    reference: SpectralReference | None = None,
    others: dict[str, NetRate] | None = None,
) -> tuple[float | None, dict[str, Any]]:
    """Detection statistic of ``nuclide`` and details for nuclides.json; see the module docstring.

    ``others`` are the net count rates of the other configured nuclides (for the cross-talk term); ``reference``
    may be shared between nuclides and is built from ``spectrum`` (defaults: :class:`SpectrumConfig`) if missing.
    """
    sigma_m = spectra.detection_smoothing_sigma_m
    excess, sd, baseline = excess_map(grid, rate, sigma_m)
    if not np.isfinite(excess).any():
        return None, {"detector": DETECTOR}
    crosstalk = np.zeros(grid.shape)
    for other in (others or {}).values():
        other_excess, _, _ = excess_map(grid, other, sigma_m)
        crosstalk = np.fmax(crosstalk, CROSSTALK_FRACTION * np.clip(other_excess, 0.0, None))
    total_sd = np.sqrt(sd**2 + crosstalk**2)
    z_map = excess / total_sd
    if reference is None:
        reference = spectral_reference(grid, spectra, spectrum or SpectrumConfig(), (nuclide,))

    east, north = grid.step_m
    radius = (max(1, math.ceil(2 * sigma_m / north)), max(1, math.ceil(2 * sigma_m / east)))
    best: dict[str, Any] | None = None
    tested = 0
    for node in _candidates(z_map, radius):
        tested += 1
        z_spec, fits, weight_sum = spectral_test(grid, nuclide, reference, node, sigma_m)
        score = min(float(z_map[node]), z_spec) if math.isfinite(z_spec) else -math.inf
        if best is None or score > best["score"]:
            per_point = weight_sum * reference.live_time_s
            best = {
                "score": score,
                "node": node,
                "map_z": float(z_map[node]),
                "spectral_z": z_spec,
                "excess_cps": float(excess[node]),
                "crosstalk_sd_cps": float(crosstalk[node]),
                "lines": [
                    {
                        "lines_keV": list(group.lines_kev),
                        "fitted_keV": _finite(fit.energy_kev, 1) if fit else None,
                        "net_cps": _finite(fit.area / per_point, 4) if fit and per_point > 0 else None,
                        "z": _finite(fit.z, 2) if fit else None,
                        "chi2_dof": _finite(fit.chi2_dof, 2) if fit else None,
                    }
                    for group, fit in zip(line_groups(nuclide, reference.fwhm_662_rel), fits, strict=True)
                ],
            }
    assert best is not None  # _candidates always returns the global maximum
    row, col = best["node"]
    score = best["score"]
    details = {
        "detector": DETECTOR,
        "map_z": _finite(best["map_z"], 2),
        "spectral_z": _finite(best["spectral_z"], 2),
        "easting": _finite(float(grid.easting[col]), 2),
        "northing": _finite(float(grid.northing[row]), 2),
        "background_cps": _finite(baseline),
        "excess_cps": _finite(best["excess_cps"]),
        "crosstalk_sd_cps": _finite(best["crosstalk_sd_cps"], 4),
        "overdispersion": _finite(overdispersion(rate), 3),
        "candidates_tested": tested,
        "lines": best["lines"],
    }
    return (_finite(score, 2) if math.isfinite(score) else None), details


def compute_verdicts(
    grid: SurveyGrid,
    config: Config,
    rates: dict[str, NetRate] | None = None,
    dose_usv_h: np.ndarray | None = None,
) -> dict[str, NuclideVerdict]:
    """Verdicts for all configured nuclides. ``rates`` may supply precomputed net count rates by name."""
    rates = dict(rates or {})
    for nuclide in config.nuclides:
        if nuclide.name not in rates:
            rates[nuclide.name] = nuclide_net_rate(grid, nuclide, config.spectrum)
    reference = spectral_reference(grid, config.spectra, config.spectrum, config.nuclides, dose_usv_h=dose_usv_h)
    verdicts = {}
    for nuclide in config.nuclides:
        others = {name: rate for name, rate in rates.items() if name != nuclide.name}
        score, details = detect(grid, nuclide, rates[nuclide.name], config.spectra, reference=reference, others=others)
        auto_present = score is not None and score >= config.spectra.detection_z
        details = {**details, "auto_present": auto_present, "threshold_z": config.spectra.detection_z}
        if nuclide.present is None:
            verdicts[nuclide.name] = NuclideVerdict(nuclide.name, auto_present, "auto", score, details)
        else:
            verdicts[nuclide.name] = NuclideVerdict(nuclide.name, nuclide.present, "config", score, details)
    return verdicts
