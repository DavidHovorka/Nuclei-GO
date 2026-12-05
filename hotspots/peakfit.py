"""Least-squares fit of photopeaks on a smooth continuum, used to confirm a nuclide spectrally.

A *line group* is the set of a nuclide's reference lines that fall into one configured energy window. Lines closer
than the detector resolution (Ir-192 296/308/316 keV, Co-57 122/136 keV) cannot be separated with NaI(Tl), so a
group is fitted as one peak: the sum of equal-area Gaussians at its lines, each with the detector FWHM at its
energy. The fit range of a group is its window from the start of the left side band to the end of the right one.

Model of the spectrum in the fit range (per channel, integrated over the channel)::

    y(E) = A * group(E; shift) + sum_k B_k * nuisance_k(E) + c0 + c1 x + c2 x^2,    x = (E - centre) / half-width

The quadratic continuum absorbs the curved Compton continuum of other sources (which a linear side-band continuum
does not); ``nuisance`` lines are other known lines inside the range that are well separated from the group. The
fit is linear in all amplitudes and weighted with the channel variances. The common energy shift of the group is
scanned within a fraction of the FWHM (the provided Cs-137 peak sits at 667 keV, not 661.7 keV) and the shift with
the largest ``A / sigma_A`` is kept. When the fit is worse than the counting statistics (reduced chi-square above
1) the uncertainty of ``A`` is scaled by ``sqrt(chi2 / dof)``, so an imperfect continuum model widens the
uncertainty instead of creating a false peak. An optional ``continuum_systematic`` fraction of the fitted continuum
under the group (within one FWHM of its energy) is added in quadrature: next to a very strong source the continuum
under a weak line is the Compton continuum of that source, and a polynomial reproduces its shape only to about a
per cent, which counting statistics alone would call a significant peak.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
from scipy.special import ndtr

from .config import NuclideConfig
from .spectra import band_mask, fwhm_kev

FWHM_TO_SIGMA = 1.0 / (2.0 * math.sqrt(2.0 * math.log(2.0)))
MAX_GAIN_SHIFT = 0.01  # largest relative energy shift (calibration error) scanned
SHIFT_STEPS = 11  # number of shifts scanned between -MAX_GAIN_SHIFT and +MAX_GAIN_SHIFT
NUISANCE_MIN_SEPARATION_FWHM = 1.5  # a known line this close to the group is not fitted separately
NUISANCE_EDGE_FWHM = 0.5  # a known line must lie this far inside the fit range to be fitted
MIN_ORDER, MAX_ORDER = 2, 5  # polynomial order range of the continuum
# A higher continuum order is used only when it lowers chi-square by more than this per extra parameter (about a
# 5 sigma improvement). Plain BIC (ln n ~ 4) lets the polynomial absorb part of a weak peak.
ORDER_PENALTY = 25.0
FIT_RANGE_FWHM = 3.0  # the fit range reaches at least this many FWHM beyond the outermost line of a group
OWN_LINE_GUARD_FWHM = 1.5  # ... but stops this far before another line of the same nuclide

# Lines of the natural background (U-238 and Th-232 series, K-40) in keV. They cancel in a difference spectrum
# when the natural background is uniform; fitting them separately keeps the test valid when it is not.
NATURAL_LINES_KEV = {
    "Pb-212": (238.6,),
    "Pb-214": (295.2, 351.9),
    "Tl-208": (583.2, 2614.5),
    "Bi-214": (609.3, 1120.3, 1238.1, 1764.5),
    "Bi-212": (727.3,),
    "Ac-228": (911.2, 969.0),
    "K-40": (1460.8,),
}


# Relative emission intensities (branching ratios, ENSDF/IAEA) for multi-line candidate groups so blended NaI(Tl)
# photopeaks match their true centroid and shape (e.g. Co-57 122.1 keV is ~8x stronger than 136.5 keV; Ir-192
# 316.5 keV dominates 296.0/308.5 keV). Unknown lines default to equal weight.
LINE_INTENSITIES_KEV: dict[float, float] = {
    122.1: 0.856,
    136.5: 0.107,
    296.0: 0.287,
    308.5: 0.297,
    316.5: 0.828,
    468.1: 0.478,
    661.7: 0.851,
    1173.2: 0.999,
    1332.5: 1.000,
}


def _line_weights(lines_kev: tuple[float, ...]) -> tuple[float, ...]:
    raw = [LINE_INTENSITIES_KEV.get(round(e, 1), 1.0) for e in lines_kev]
    total = sum(raw)
    return tuple(w / total for w in raw) if total > 0 else tuple(1.0 / len(lines_kev) for _ in lines_kev)


@dataclass(frozen=True)
class LineGroup:
    lines_kev: tuple[float, ...]  # reference lines fitted as one peak
    fit_range_kev: tuple[float, float]  # channels wholly inside this range are fitted
    weights: tuple[float, ...] = ()  # relative line weights summing to 1; empty -> derived from LINE_INTENSITIES_KEV

    def __post_init__(self) -> None:
        if not self.weights:
            object.__setattr__(self, "weights", _line_weights(self.lines_kev))

    @property
    def energy_kev(self) -> float:
        return float(sum(e * w for e, w in zip(self.lines_kev, self.weights, strict=True)))


@dataclass(frozen=True)
class PeakFit:
    """Fitted area of one line group."""

    energy_kev: float  # mean energy of the group after the fitted shift
    shift_kev: float  # fitted shift of the group relative to its reference lines
    area: float  # net counts in the group (sum over its lines)
    sigma: float  # one standard deviation of ``area``, scaled by sqrt(chi2/dof) when that is above 1
    chi2_dof: float  # reduced chi-square of the fit
    order: int = 2  # polynomial order of the continuum
    # For plotting: index of the first fitted channel, the fitted model and its continuum part (all channels of the
    # fit range, counts per channel).
    first_channel: int = field(default=0, compare=False)
    model: np.ndarray | None = field(default=None, compare=False, repr=False)
    continuum: np.ndarray | None = field(default=None, compare=False, repr=False)

    @property
    def z(self) -> float:
        return self.area / self.sigma if self.sigma > 0 else 0.0


def line_groups(nuclide: NuclideConfig, fwhm_662_rel: float) -> list[LineGroup]:
    """One line group per configured window of ``nuclide``: the reference lines inside its peak range.

    A window without a reference line is represented by a line at the centre of its peak range. The fit range is
    the window (left band to right band) widened to ``FIT_RANGE_FWHM`` beyond the outermost lines, because a
    quadratic continuum needs more than the side bands to be pinned down, but never closer than
    ``OWN_LINE_GUARD_FWHM`` to another line of the nuclide (which is fitted in its own group).
    """
    groups = []
    for window in nuclide.windows:
        lines = tuple(line for line in nuclide.lines_kev if window.peak[0] <= line <= window.peak[1])
        lines = lines or (0.5 * (window.peak[0] + window.peak[1]),)
        low = min(window.left[0], min(lines) - FIT_RANGE_FWHM * fwhm_kev(min(lines), fwhm_662_rel))
        high = max(window.right[1], max(lines) + FIT_RANGE_FWHM * fwhm_kev(max(lines), fwhm_662_rel))
        for other in nuclide.lines_kev:
            if other in lines:
                continue
            guard = OWN_LINE_GUARD_FWHM * fwhm_kev(other, fwhm_662_rel)
            if other < min(lines):
                low = max(low, min(other + guard, window.left[0]))
            else:
                high = min(high, max(other - guard, window.right[1]))
        groups.append(LineGroup(lines, (max(low, 0.0), high)))
    return groups


def gaussian_counts(edges_kev: np.ndarray, energy_kev: float, fwhm: float) -> np.ndarray:
    """Fraction of a unit-area Gaussian line falling into each channel."""
    if not (math.isfinite(fwhm) and fwhm > 0):
        raise ValueError("fwhm must be a positive finite number")
    sigma = fwhm * FWHM_TO_SIGMA
    return ndtr((edges_kev[1:] - energy_kev) / sigma) - ndtr((edges_kev[:-1] - energy_kev) / sigma)


def nuisance_lines(
    group: LineGroup,
    candidates: Sequence[float],
    fwhm_662_rel: float,
    separation_fwhm: float = NUISANCE_MIN_SEPARATION_FWHM,
) -> list[float]:
    """Known lines in the fit range of ``group`` that are fitted with their own free amplitude.

    Near-coincident nuisance lines (each closer than half a FWHM to the previous one) are merged to their mean
    energy so the least-squares design matrix stays well-conditioned. Lines without a positive width (at or
    below 0 keV) are ignored.
    """
    low, high = group.fit_range_kev
    keep: list[list[float]] = []
    for energy in sorted(set(candidates)):
        width = fwhm_kev(energy, fwhm_662_rel)
        if not width > 0:
            continue
        inside = low + NUISANCE_EDGE_FWHM * width <= energy <= high - NUISANCE_EDGE_FWHM * width
        apart = all(abs(energy - line) > separation_fwhm * width for line in group.lines_kev)
        if not (inside and apart):
            continue
        if keep and energy - keep[-1][-1] < 0.5 * width:
            keep[-1].append(energy)
        else:
            keep.append([energy])
    return [float(np.mean(cluster)) for cluster in keep]


def fit_group(
    spectrum: np.ndarray,
    variance: np.ndarray,
    edges_kev: np.ndarray,
    group: LineGroup,
    fwhm_662_rel: float,
    nuisance_kev: Sequence[float] = (),
    separation_fwhm: float = NUISANCE_MIN_SEPARATION_FWHM,
    continuum_systematic: float = 0.0,
) -> PeakFit | None:
    """Fit the area of ``group`` in ``spectrum`` (1-D counts per channel) with per-channel ``variance``.

    Returns ``None`` when the fit range has too few channels for the model, the inputs are not finite or the
    detector resolution or a line energy is not positive.
    """
    if not (math.isfinite(fwhm_662_rel) and fwhm_662_rel > 0):
        return None
    if not all(math.isfinite(e) and e > 0 for e in group.lines_kev):
        return None
    mask = band_mask(edges_kev, *group.fit_range_kev)
    if not mask.any():
        return None
    lo_edges = edges_kev[:-1][mask]
    hi_edges = edges_kev[1:][mask]
    channel_edges = np.append(lo_edges, hi_edges[-1:])
    y = np.asarray(spectrum, dtype=float)[mask]
    var = np.asarray(variance, dtype=float)[mask]
    if not (np.isfinite(y).all() and np.isfinite(var).all()):
        return None
    # Nuisance lines must lie inside the spectrum too: a line beyond its last channel would get an all-zero column.
    low, high = max(group.fit_range_kev[0], float(edges_kev[0])), min(group.fit_range_kev[1], float(edges_kev[-1]))
    covered = group if (low, high) == group.fit_range_kev else LineGroup(group.lines_kev, (low, high), group.weights)
    nuisance = nuisance_lines(covered, nuisance_kev, fwhm_662_rel, separation_fwhm)
    if y.size < 4 + len(nuisance) + 3:
        return None
    # A channel with zero expected counts still has a quantum of variance; this keeps the weights finite.
    positive = var[var > 0]
    floor = float(positive.min()) if positive.size else 1.0
    weight = 1.0 / np.sqrt(np.where(var > 0, var, floor))

    centres = 0.5 * (channel_edges[:-1] + channel_edges[1:])
    mid, half = 0.5 * (centres[0] + centres[-1]), 0.5 * (centres[-1] - centres[0])
    if not half > 0:
        return None
    x = (centres - mid) / half
    under_peak = np.abs(centres - group.energy_kev) <= fwhm_kev(group.energy_kev, fwhm_662_rel)
    lines = [gaussian_counts(channel_edges, e, fwhm_kev(e, fwhm_662_rel)) for e in nuisance]

    def template(gain: float) -> np.ndarray:
        total = np.zeros(y.size)
        for line, line_weight in zip(group.lines_kev, group.weights, strict=True):
            total += line_weight * gaussian_counts(channel_edges, line * (1 + gain), fwhm_kev(line, fwhm_662_rel))
        return total

    # Estimate calibration shift at MIN_ORDER first so a shifted peak (e.g. Cs-137 at 667 keV) does not force
    # a needlessly high continuum polynomial order before the gain scan.
    gains = np.linspace(-MAX_GAIN_SHIFT, MAX_GAIN_SHIFT, SHIFT_STEPS)
    base_fixed = [x**k for k in range(MIN_ORDER + 1)] + lines
    best_gain, best_rss = 0.0, math.inf
    for gain in gains:
        design = np.column_stack([template(float(gain)), *base_fixed]) * weight[:, None]
        coef, *_ = np.linalg.lstsq(design, y * weight, rcond=None)
        resid = y * weight - design @ coef
        rss = float(resid @ resid)
        if rss < best_rss:
            best_rss, best_gain = rss, float(gain)

    # Continuum order: lowest chi-square plus ORDER_PENALTY per parameter at the estimated shift.
    best_bic, fixed, order_used = math.inf, [], MIN_ORDER
    for order in range(MIN_ORDER, MAX_ORDER + 1):
        if y.size < order + 2 + len(lines) + 3:
            break
        candidate = [x**k for k in range(order + 1)] + lines
        design = np.column_stack([template(best_gain), *candidate]) * weight[:, None]
        coef, *_ = np.linalg.lstsq(design, y * weight, rcond=None)
        resid = y * weight - design @ coef
        bic = float(resid @ resid) + design.shape[1] * ORDER_PENALTY
        if bic < best_bic:
            best_bic, fixed, order_used = bic, candidate, order
    if not fixed:
        return None
    n_params = 1 + len(fixed)

    best: PeakFit | None = None
    for gain in gains:
        shift = gain * group.energy_kev
        design = np.column_stack([template(float(gain)), *fixed])
        weighted = design * weight[:, None]
        try:
            coef, *_ = np.linalg.lstsq(weighted, y * weight, rcond=None)
            # Variance of A from the SVD of the weighted design matrix, not by inverting the normal matrix, which
            # squares the condition number: an almost collinear column then gives a meaningless (even negative)
            # variance instead of an error.
            _, s, vt = np.linalg.svd(weighted, full_matrices=False)
        except np.linalg.LinAlgError:
            continue
        if s[-1] <= np.finfo(float).eps * max(weighted.shape) * s[0]:
            continue  # rank deficient: the area is not determined
        var_a = float(np.sum((vt[:, 0] / s) ** 2))
        resid = (y - design @ coef) * weight
        dof = y.size - n_params
        chi2_dof = float(resid @ resid) / dof
        if not (math.isfinite(chi2_dof) and math.isfinite(var_a) and var_a > 0):
            continue
        sigma = math.sqrt(var_a) * max(1.0, math.sqrt(chi2_dof))
        model = design @ coef
        if continuum_systematic > 0:
            continuum_under = abs(float((model - design[:, 0] * coef[0])[under_peak].sum()))
            sigma = math.hypot(sigma, continuum_systematic * continuum_under)
        fit = PeakFit(
            energy_kev=group.energy_kev + float(shift),
            shift_kev=float(shift),
            area=float(coef[0]),
            sigma=sigma,
            chi2_dof=chi2_dof,
            order=order_used,
            first_channel=int(np.argmax(mask)),
            model=model,
            continuum=model - design[:, 0] * coef[0],
        )
        if best is None or fit.z > best.z:
            best = fit
    return best
