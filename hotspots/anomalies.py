"""Unexplained local spectral features (L2: "what is there that should not be?").

The verdicts test only the configured candidates. A local photopeak of anything else (another radionuclide, a
locally enhanced natural line, a buried or shielded source) would go unreported, so the spectra step also scans
the survey for local excesses that the candidates do not explain:

1. **Energy bands.** Bands two FWHM wide, centred every half FWHM from ``SCAN_MIN_KEV`` to ``SCAN_MAX_KEV`` (the
   spectra above about 1.6 MeV are sparse simulation output, see ``docs/dataset.md``).
2. **Expected rate.** In every band the count rate per node is fitted robustly (:func:`hotspots.stripping.robust_fit`)
   as a constant plus the linear and quadratic terms of every strong nuclide's net rate (the same cross-talk model
   as the stripping). Whatever the strong sources and a flat background explain is removed.
3. **Local excess.** The residual is smoothed with ``spectra.detection_smoothing_sigma_m`` and divided by its
   counting uncertainty (with over-dispersion). Local maxima at ``MAP_Z`` or more are candidates.
4. **Exclusions.** Next to a strong source (where its smoothed rate exceeds ``NEAR_SOURCE_FRACTION`` of its peak)
   the spectral shape changes with the geometry and the band model leaves residual rings; candidates there are
   skipped. So are bands at the lines, Compton edges and backscatter peaks of the strong nuclides.
5. **Peak confirmation.** The spectra around the candidate (Gaussian weights) minus their prediction from a ring
   around it (regressed on the strong sources' rates, so a nearby strong field cancels) must contain a Gaussian
   peak at the band energy at ``PEAK_Z`` or more (:func:`hotspots.peakfit.fit_group` with a polynomial continuum
   and the 1 % continuum systematic). A broad
   continuum difference does not pass; a photopeak does.
6. **Features.** Confirmed candidates closer than ``MERGE_DISTANCE_M`` and one FWHM in energy are merged. A feature
   reports the fitted energy, the place of its strongest node, the extent of the area at half its significance in
   its band and whether that area is elongated (a line, e.g. a pipe or a cable trench), and the nearest known line.
   Features at a line of a candidate reported present are dropped: the verdict already explains them (a weak
   present source is not strong enough to be a regressor of the band model).

The thresholds were checked on synthetic surveys (``scripts/validate_detection.py``), which contain no such
features: none were reported there.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.ndimage import label, maximum_filter

from .config import Config
from .dataset import SurveyGrid
from .peakfit import NATURAL_LINES_KEV, LineGroup, fit_group
from .smoothing import smooth, smooth_variance
from .spectra import NetRate, channel_edges_kev, fwhm_kev
from .stripping import StrippingResult, _basis, robust_fit
from .verdicts import CONTINUUM_SYSTEMATIC, overdispersion

SCAN_MIN_KEV = 60.0
SCAN_MAX_KEV = 1600.0
MAP_Z = 8.0  # local excess needed to test a node spectrally (many bands and nodes are scanned)
PEAK_Z = 5.0  # peak significance in the local difference spectrum
NEAR_SOURCE_FRACTION = 0.05  # nodes where a strong source exceeds this fraction of its peak rate are skipped
MAX_CANDIDATES_PER_BAND = 5
MERGE_DISTANCE_M = 10.0
EXTENT_Z = 3.0  # the extent of a feature is its connected area at half its peak significance, but at least this
ELONGATION = 3.0  # ratio of principal axes from which an area is called linear
RING_INNER, RING_OUTER = 2.5, 6.0  # ring around a candidate, in units of the smoothing sigma
KNOWN_LINE_FWHM = 0.5  # a feature this close to a known line is labelled with it
ELECTRON_MASS_KEV = 511.0


@dataclass(frozen=True)
class SpectralFeature:
    energy_kev: float  # fitted peak energy
    peak_z: float  # significance of the peak in the local difference spectrum
    map_z: float  # significance of the local excess in its energy band
    excess_cps: float  # smoothed excess count rate in the band at the strongest node
    row: int
    col: int
    easting: float
    northing: float
    area_m2: float  # area at EXTENT_Z in the band
    length_m: float  # extent along the major axis of that area (4 standard deviations of the node positions)
    width_m: float
    linear: bool
    known_line: str | None  # e.g. "Pb-214 352 keV (natural)" or "Ir-192 316.5 keV (candidate)"

    def as_dict(self) -> dict[str, Any]:
        return {
            "energy_keV": round(self.energy_kev, 1),
            "peak_z": round(self.peak_z, 2),
            "map_z": round(self.map_z, 2),
            "excess_cps": round(self.excess_cps, 3),
            "easting": round(self.easting, 2),
            "northing": round(self.northing, 2),
            "area_m2": round(self.area_m2, 1),
            "length_m": round(self.length_m, 1),
            "width_m": round(self.width_m, 1),
            "linear": self.linear,
            "known_line": self.known_line,
        }


def _scan_energies(fwhm_662_rel: float, max_kev: float) -> list[float]:
    energies, energy = [], SCAN_MIN_KEV
    while energy <= min(SCAN_MAX_KEV, max_kev):
        energies.append(energy)
        energy += 0.5 * float(fwhm_kev(energy, fwhm_662_rel))
    return energies


def _compton_edge(energy: float) -> float:
    return energy * 2 * energy / ELECTRON_MASS_KEV / (1 + 2 * energy / ELECTRON_MASS_KEV)


def _excluded_energies(config: Config, strong: list[str]) -> list[float]:
    """Lines, Compton edges and backscatter peaks of the strong nuclides."""
    out = []
    for name in strong:
        for line in config.nuclide(name).lines_kev:
            edge = _compton_edge(line)
            out += [line, edge, line - edge]
    return out


def _known_line(energy: float, config: Config, present: set[str], fwhm_662_rel: float) -> str | None:
    width = float(fwhm_kev(energy, fwhm_662_rel))
    best: tuple[float, str] | None = None
    for nuclide in config.nuclides:
        state = "present candidate" if nuclide.name in present else "candidate"
        for line in nuclide.lines_kev:
            if abs(line - energy) <= KNOWN_LINE_FWHM * width and (best is None or abs(line - energy) < best[0]):
                best = (abs(line - energy), f"{nuclide.name} {line:g} keV ({state})")
    for name, lines in NATURAL_LINES_KEV.items():
        for line in lines:
            if abs(line - energy) <= KNOWN_LINE_FWHM * width and (best is None or abs(line - energy) < best[0]):
                best = (abs(line - energy), f"{name} {line:g} keV (natural)")
    return best[1] if best else None


def _local_difference(
    grid: SurveyGrid, node: tuple[int, int], sigma_m: float, quantum: int, regressors: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Gaussian-weighted spectra around ``node`` minus their prediction from the ring around it, and its variance.

    Every channel of the ring spectra is regressed on a constant and ``regressors`` (the strong sources' terms) and
    the regression is evaluated at the weighted regressors of the inner nodes. Without strong sources this is the
    ring mean scaled to the inner weight; with them it cancels the gradient of a nearby strong field, which a plain
    ring mean would turn into a curved continuum difference. The prediction is a fixed linear combination ``h`` of
    the ring spectra, so its variance is ``quantum * sum h^2 N``.
    """
    rows, cols = np.indices(grid.shape)
    east, north = grid.step_m
    d2 = ((rows - node[0]) * north) ** 2 + ((cols - node[1]) * east) ** 2
    sigma = max(sigma_m, 0.5 * max(east, north))
    usable = grid.valid & np.isfinite(regressors).all(axis=-1)
    weights = np.exp(-0.5 * d2 / sigma**2) * (d2 <= (3 * sigma) ** 2) * usable
    ring = (d2 >= (RING_INNER * sigma) ** 2) & (d2 <= (RING_OUTER * sigma) ** 2) & usable
    zeros = np.zeros(grid.n_channels)
    basis_ring = np.column_stack([np.ones(int(ring.sum())), regressors[ring]])
    if not (weights > 0).any() or ring.sum() < 3 * basis_ring.shape[1]:
        return zeros, zeros.copy()
    inner = weights > 0
    w = weights[inner]
    target = np.concatenate([[w.sum()], w @ regressors[inner]])
    h = target @ np.linalg.pinv(basis_ring)  # prediction = h @ ring spectra
    # One coefficient per node: the inner area and the ring overlap (3 sigma against 2.5 sigma), so a node in both
    # enters once with its combined weight and the variance includes that covariance.
    coefficient = weights.copy()
    coefficient[ring] -= h
    used = coefficient != 0
    spectra = grid.counts[used].astype(float)
    c = coefficient[used]
    return c @ spectra, quantum * ((c**2) @ spectra)


def _extent(z: np.ndarray, node: tuple[int, int], grid: SurveyGrid) -> tuple[float, float, float]:
    """Area, length and width (m) of the connected area around ``node`` at half its significance (at least
    EXTENT_Z), so a compact feature is not merged with broad low-level residuals of its band."""
    threshold = max(EXTENT_Z, 0.5 * float(z[node]))
    labels, _ = label(np.nan_to_num(z, nan=-np.inf) >= threshold, structure=np.ones((3, 3), dtype=int))
    region = labels == labels[node]
    if not labels[node]:
        region = np.zeros_like(region)
        region[node] = True
    rows, cols = np.nonzero(region)
    east, north = grid.step_m
    area = float(region.sum()) * east * north
    if rows.size < 3:
        return area, math.sqrt(area), math.sqrt(area)
    points = np.column_stack([cols * east, rows * north])
    eigen = np.sort(np.linalg.eigvalsh(np.cov(points.T)))[::-1]
    length, width = (4 * math.sqrt(max(v, 0.0)) for v in eigen)
    return area, max(length, east), max(width, min(east, north))


def find_features(
    grid: SurveyGrid, config: Config, stripping: StrippingResult, present: set[str]
) -> list[SpectralFeature]:
    """Unexplained local photopeaks of the survey (see the module docstring), strongest first."""
    spectrum = config.spectrum
    edges = channel_edges_kev(grid.n_channels, spectrum)
    centres = 0.5 * (edges[:-1] + edges[1:])
    quantum = grid.count_scale_factor()
    live = spectrum.live_time_s
    sigma_m = config.spectra.detection_smoothing_sigma_m
    strong = list(stripping.strong_sources)

    columns: list[np.ndarray] = []
    near_source = np.zeros(grid.shape, dtype=bool)
    for name in strong:
        rate = stripping.rates[name].cps
        finite = np.abs(rate[np.isfinite(rate)])
        top = float(finite.max()) if finite.size and finite.max() > 0 else 1.0
        columns += list(_basis(rate, top))
        smoothed = smooth(rate, sigma_m, grid.step_m)
        peak = float(np.nanmax(smoothed)) if np.isfinite(smoothed).any() else 0.0
        if peak > 0:
            near_source |= np.nan_to_num(smoothed, nan=0.0) >= NEAR_SOURCE_FRACTION * peak
    regressors = np.stack(columns, axis=-1) if columns else np.zeros((*grid.shape, 0))
    usable = grid.valid & np.isfinite(regressors).all(axis=-1)
    excluded = _excluded_energies(config, strong)
    east, north = grid.step_m
    radius = (max(1, math.ceil(2 * sigma_m / north)), max(1, math.ceil(2 * sigma_m / east)))

    confirmed: list[SpectralFeature] = []
    for energy in _scan_energies(spectrum.fwhm_662_rel, float(edges[-1])):
        width = float(fwhm_kev(energy, spectrum.fwhm_662_rel))
        if any(abs(energy - e) <= 1.5 * float(fwhm_kev(max(e, 1.0), spectrum.fwhm_662_rel)) for e in excluded):
            continue
        band = (centres >= energy - width) & (centres < energy + width)
        if not band.any():
            continue
        counts = grid.counts[..., band].sum(axis=-1).astype(float)
        rate = counts / live
        sigma = np.sqrt(quantum * np.clip(counts, 1.0, None)) / live
        fitted = robust_fit(rate[usable], sigma[usable], regressors[usable])
        if fitted is None:
            continue
        beta = fitted[0]
        expected = beta[0] + (regressors @ beta[1:] if regressors.shape[-1] else 0.0)
        residual = np.where(grid.valid, rate - expected, np.nan)
        smoothed = smooth(residual, sigma_m, grid.step_m)
        sd = np.sqrt(smooth_variance(np.where(grid.valid, sigma**2, np.nan), sigma_m, grid.step_m))
        sd = sd * overdispersion(NetRate(residual, np.where(grid.valid, sigma, np.nan)))
        with np.errstate(invalid="ignore", divide="ignore"):
            z = smoothed / sd
        filled = np.where(np.isfinite(z) & ~near_source, z, -np.inf)
        size = (2 * radius[0] + 1, 2 * radius[1] + 1)
        peaks = (filled == maximum_filter(filled, size=size, mode="constant", cval=-np.inf)) & (filled >= MAP_Z)
        rows, cols = np.nonzero(peaks)
        order = np.argsort(-filled[rows, cols], kind="stable")[:MAX_CANDIDATES_PER_BAND]
        for i in order:
            node = (int(rows[i]), int(cols[i]))
            diff, variance = _local_difference(grid, node, sigma_m, quantum, regressors)
            group = LineGroup((energy,), (max(energy - 3.5 * width, float(edges[0])), energy + 3.5 * width), (1.0,))
            fit = fit_group(
                diff, variance, edges, group, spectrum.fwhm_662_rel, continuum_systematic=CONTINUUM_SYSTEMATIC
            )
            if fit is None or fit.z < PEAK_Z:
                continue
            area, length, breadth = _extent(z, node, grid)
            confirmed.append(
                SpectralFeature(
                    energy_kev=fit.energy_kev,
                    peak_z=fit.z,
                    map_z=float(z[node]),
                    excess_cps=float(smoothed[node]),
                    row=node[0],
                    col=node[1],
                    easting=float(grid.easting[node[1]]),
                    northing=float(grid.northing[node[0]]),
                    area_m2=area,
                    length_m=length,
                    width_m=breadth,
                    linear=length >= ELONGATION * breadth,
                    known_line=_known_line(fit.energy_kev, config, present, spectrum.fwhm_662_rel),
                )
            )
    # A line of a present candidate is explained by its verdict (a weak source is not a stripping regressor).
    explained = [f for f in confirmed if not (f.known_line and f.known_line.endswith("(present candidate)"))]
    return _merge(explained, spectrum.fwhm_662_rel)


def _merge(features: list[SpectralFeature], fwhm_662_rel: float) -> list[SpectralFeature]:
    """Keep the strongest of features within one FWHM in energy and closer than MERGE_DISTANCE_M (or the
    length of the kept feature, so the strongest node of a long line stands for the whole line)."""
    kept: list[SpectralFeature] = []
    for feature in sorted(features, key=lambda f: -f.peak_z):
        width = float(fwhm_kev(feature.energy_kev, fwhm_662_rel))
        if any(
            math.hypot(feature.easting - k.easting, feature.northing - k.northing) <= max(MERGE_DISTANCE_M, k.length_m)
            and abs(feature.energy_kev - k.energy_kev) <= width
            for k in kept
        ):
            continue
        kept.append(feature)
    return kept
