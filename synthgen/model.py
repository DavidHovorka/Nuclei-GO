"""Empirical radial kernel model learned from a reference dataset.

Model: for every point,
    mean_spectrum = background_spectrum + sum_k strength_k * K_nuclide(r_k)
    dose          = background_dose     + sum_k strength_k * D_nuclide(r_k)
where r_k is the horizontal distance to source k. Kernels are piecewise linear
in distance up to TAIL_START_M and follow a fixed physical falloff beyond it,
which keeps the background identifiable in the least-squares fit.
"""

from __future__ import annotations

import dataclasses
import json
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from synthgen.dataset import Dataset
from synthgen.errors import SynthgenError, describe_nuclides, is_finite_number, is_nuclide_name

FORMAT_VERSION = 1
NODES_M = np.array([0, 0.5, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 7, 8, 10, 12, 14, 17, 20.0])
TAIL_START_M = float(NODES_M[-1])
TAIL_MU_PER_M = 0.009  # Approximate air attenuation for 0.6 to 1.3 MeV photons.
TAIL_H_M = 2.0
MONOTONE_FROM_M = 1.0  # Inside a disc source, band spectra legitimately change shape.
MONOTONE_BAND_CHANNELS = 16  # 48 keV, roughly one photopeak FWHM at 662 keV.
MIN_SPECTRAL_NODE_WEIGHT = 2.0  # Summed interpolation weight, roughly "two spectra".
LIVE_TIME_S = 180.0
MIN_DOSE_USV_H = 1e-6  # Floor for noise-free and noisy dose rates, so doses stay positive.


@dataclass(frozen=True)
class PlacedSource:
    """A source in absolute EPSG:3045 coordinates."""

    nuclide: str
    e: float
    n: float
    strength: float = 1.0


def tail_falloff(r: np.ndarray) -> np.ndarray:
    return np.exp(-TAIL_MU_PER_M * r) / (r**2 + TAIL_H_M**2)


def radial_basis(r: np.ndarray) -> np.ndarray:
    """Interpolation weights of distances `r` onto NODES_M, shape (len(r), len(NODES_M))."""
    r = np.asarray(r, dtype=float)
    weights = np.zeros((len(r), len(NODES_M)))
    inside = r < TAIL_START_M
    ri = r[inside]
    j = np.clip(np.searchsorted(NODES_M, ri, side="right") - 1, 0, len(NODES_M) - 2)
    t = (ri - NODES_M[j]) / (NODES_M[j + 1] - NODES_M[j])
    rows = np.nonzero(inside)[0]
    weights[rows, j] = 1 - t
    weights[rows, j + 1] += t
    weights[~inside, -1] = tail_falloff(r[~inside]) / tail_falloff(TAIL_START_M)
    return weights


def decreasing_fit(values: np.ndarray, weights: np.ndarray | None = None) -> np.ndarray:
    """Weighted least-squares non-increasing fit (pool adjacent violators)."""
    weights = np.ones(len(values)) if weights is None else np.asarray(weights, dtype=float)
    if len(values) == 0:
        return np.zeros(0)
    if (weights <= 0).any():
        raise ValueError("decreasing_fit needs positive weights.")
    blocks: list[list[float]] = []  # [weighted sum, weight, item count]
    for v, w in zip(values, weights, strict=True):
        blocks.append([float(v) * w, float(w), 1])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] < blocks[-1][0] / blocks[-1][1]:
            total, weight, count = blocks.pop()
            blocks[-1][0] += total
            blocks[-1][1] += weight
            blocks[-1][2] += count
    return np.concatenate([np.full(c, s / w) for s, w, c in blocks])


def _band_targets(totals: np.ndarray, groups: np.ndarray | None = None) -> np.ndarray:
    """Non-negative target totals that never increase with distance beyond MONOTONE_FROM_M.

    `groups` labels tied nodes (equal labels share one coefficient; labels grow with
    distance). Tied nodes are fitted as one unit weighted by their count, and a group
    that crosses MONOTONE_FROM_M is constrained as a whole, so ties survive the fit.
    Unconstrained inner nodes keep their own total.
    """
    groups = np.arange(len(NODES_M)) if groups is None else np.asarray(groups)
    first_far = int(np.argmax(NODES_M >= MONOTONE_FROM_M))
    constrained = groups >= groups[first_far]
    targets = np.clip(totals, 0, None)
    _, inverse, counts = np.unique(groups[constrained], return_inverse=True, return_counts=True)
    group_totals = np.bincount(inverse, weights=totals[constrained]) / counts
    targets[constrained] = np.clip(decreasing_fit(group_totals, counts), 0, None)[inverse]
    return targets


def make_monotone(kernel: np.ndarray, groups: np.ndarray | None = None) -> np.ndarray:
    """Return a non-negative kernel that never increases with distance beyond MONOTONE_FROM_M.

    Dose kernels (nodes,) are fitted directly. Spectral kernels (nodes x channels)
    are handled per energy band of MONOTONE_BAND_CHANNELS channels: the band total
    of every node is replaced by its target (see _band_targets) and spread over
    the node's positive channels in proportion to their values. For all-positive
    bands that is plain rescaling, which keeps the spectral shape. Negative noise
    channels become zero, so the summed mean never needs clipping and the band
    totals, and therefore the total count rate, are exactly as fitted. A node with
    no positive channel in a band uses the channel pattern of the nearest node
    that has one. Channels that are zero at every node (empty in every reference
    spectrum) stay zero. Fitting per band stops noise in one energy region (for
    example scatter from other sources) from distorting photopeaks elsewhere.
    With `groups`, tied nodes (which must hold equal values) stay equal.
    """
    out = np.array(kernel, dtype=float, copy=True)
    if out.ndim == 1:
        return _band_targets(out, groups)
    for start in range(0, out.shape[1], MONOTONE_BAND_CHANNELS):
        band = out[:, start : start + MONOTONE_BAND_CHANNELS]
        targets = _band_targets(band.sum(axis=1), groups)
        positive = np.clip(band, 0, None)
        weight_sums = positive.sum(axis=1)
        has_pattern = np.nonzero(weight_sums > 0)[0]
        new_band = np.zeros_like(band)
        labels = np.arange(len(band)) if groups is None else np.asarray(groups)
        donors: dict[int, int] = {}  # One pattern per tie group, so tied nodes stay identical.
        for i in range(len(band)):
            if targets[i] <= 0 or len(has_pattern) == 0:
                continue
            label = int(labels[i])
            if label not in donors:
                members = np.nonzero(labels == label)[0]
                own = members[weight_sums[members] > 0]
                if len(own):
                    donors[label] = int(own[0])
                else:
                    gaps = np.abs(NODES_M[has_pattern][:, None] - NODES_M[members][None, :]).min(axis=1)
                    donors[label] = int(has_pattern[np.argmin(gaps)])
            j = donors[label]
            new_band[i] = targets[i] * positive[j] / weight_sums[j]
        out[:, start : start + MONOTONE_BAND_CHANNELS] = new_band
    return out


def _design(e: np.ndarray, n: np.ndarray, nuclides: tuple[str, ...], sources: list[PlacedSource]) -> np.ndarray:
    blocks = [np.ones((len(e), 1))]
    for nuclide in nuclides:
        block = np.zeros((len(e), len(NODES_M)))
        for s in sources:
            if s.nuclide == nuclide:
                block += s.strength * radial_basis(np.hypot(e - s.e, n - s.n))
        blocks.append(block)
    return np.hstack(blocks)


def _model_array(value: object, shape: tuple[int, ...] | None) -> np.ndarray:
    """Validate one model array and return it as float; `shape` None means a non-empty 1-D spectrum."""
    array = np.asarray(value)
    if array.dtype == bool or not (np.issubdtype(array.dtype, np.integer) or np.issubdtype(array.dtype, np.floating)):
        raise SynthgenError("Model arrays must contain real numbers.")
    if (array.ndim != 1 or array.size == 0) if shape is None else array.shape != shape:
        raise SynthgenError("Model arrays have inconsistent shapes.")
    array = array.astype(float)
    if not np.isfinite(array).all():
        raise SynthgenError("Model contains non-finite values.")
    if (array < 0).any():
        raise SynthgenError("Model contains negative values.")
    return array


@dataclass
class KernelModel:
    nuclides: tuple[str, ...]
    background_spectrum: np.ndarray
    background_dose_usv_h: float
    spectrum_kernels: dict[str, np.ndarray]
    dose_kernels: dict[str, np.ndarray]
    count_scale: int
    dose_noise: float
    reference_sha256: str = ""
    diagnostics: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        # Nuclide names become output file names, so they must be plain names such as Cs-137.
        if not self.nuclides or not all(is_nuclide_name(nu) for nu in self.nuclides):
            raise SynthgenError("Model contains an invalid nuclide name.")
        if len(set(self.nuclides)) != len(self.nuclides):
            raise SynthgenError("Model lists a nuclide more than once.")
        if set(self.spectrum_kernels) != set(self.nuclides) or set(self.dose_kernels) != set(self.nuclides):
            raise SynthgenError("Model kernels do not match its nuclide list.")
        if not (isinstance(self.count_scale, int) and not isinstance(self.count_scale, bool)) or not (
            1 <= self.count_scale <= 1_000_000
        ):
            raise SynthgenError("Model count scale must be a positive integer.")
        if not (is_finite_number(self.dose_noise) and 0 <= self.dose_noise < 1):
            raise SynthgenError("Model dose noise must be between 0 and 1.")
        if not is_finite_number(self.background_dose_usv_h):
            raise SynthgenError("Model contains non-finite values.")
        if self.background_dose_usv_h < 0:
            raise SynthgenError("Model contains negative values.")
        self.background_dose_usv_h = float(self.background_dose_usv_h)
        self.background_spectrum = _model_array(self.background_spectrum, None)
        n_channels = len(self.background_spectrum)
        self.spectrum_kernels = {
            nu: _model_array(k, (len(NODES_M), n_channels)) for nu, k in self.spectrum_kernels.items()
        }
        self.dose_kernels = {nu: _model_array(k, (len(NODES_M),)) for nu, k in self.dose_kernels.items()}

    @property
    def n_channels(self) -> int:
        return len(self.background_spectrum)

    def check_nuclide(self, nuclide: str, where: str = "source") -> None:
        if nuclide not in self.nuclides:
            raise SynthgenError(
                f"{where}: unsupported nuclide; this model supports {describe_nuclides(self.nuclides)}."
            )

    def expected(
        self, e: np.ndarray, n: np.ndarray, sources: list[PlacedSource], background_scale: float = 1.0
    ) -> tuple[np.ndarray, np.ndarray, dict[str, np.ndarray]]:
        """Noise-free mean spectra, dose rate in uSv/h and per-nuclide count rate in cps."""
        mean = np.tile(self.background_spectrum * background_scale, (len(e), 1))
        dose = np.full(len(e), self.background_dose_usv_h * background_scale)
        per_nuclide = {nuclide: np.zeros(len(e)) for nuclide in self.nuclides}
        for s in sources:
            self.check_nuclide(s.nuclide)
            weights = s.strength * radial_basis(np.hypot(e - s.e, n - s.n))
            contribution = weights @ self.spectrum_kernels[s.nuclide]
            mean += contribution
            dose += weights @ self.dose_kernels[s.nuclide]
            per_nuclide[s.nuclide] += contribution.sum(axis=1) / LIVE_TIME_S
        return np.clip(mean, 0, None), np.clip(dose, MIN_DOSE_USV_H, None), per_nuclide

    def save(self, path: str | Path) -> None:
        meta = {
            "format_version": FORMAT_VERSION,
            "nuclides": list(self.nuclides),
            "background_dose_usv_h": self.background_dose_usv_h,
            "count_scale": self.count_scale,
            "dose_noise": self.dose_noise,
            "reference_sha256": self.reference_sha256,
            "diagnostics": self.diagnostics,
        }
        arrays = {"background_spectrum": self.background_spectrum, "nodes_m": NODES_M}
        for i, nuclide in enumerate(self.nuclides):
            arrays[f"spectrum_kernel_{i}"] = self.spectrum_kernels[nuclide]
            arrays[f"dose_kernel_{i}"] = self.dose_kernels[nuclide]
        with open(path, "wb") as fh:
            np.savez(fh, meta=np.array(json.dumps(meta)), **arrays)

    @classmethod
    def load(cls, path: str | Path) -> KernelModel:
        try:
            with open(path, "rb") as fh, np.load(fh, allow_pickle=False) as data:
                meta = json.loads(str(data["meta"]))
                version = meta.get("format_version")
                if type(version) is not int or version != FORMAT_VERSION:
                    raise SynthgenError("Unsupported model format version.")
                if type(meta["count_scale"]) is not int:  # int() would silently truncate 2.5 or parse "6".
                    raise SynthgenError("Model file is not a valid synthgen model.")
                if not np.array_equal(data["nodes_m"], NODES_M):
                    raise SynthgenError("Model was built with different kernel nodes.")
                nuclides = tuple(meta["nuclides"])
                return cls(
                    nuclides=nuclides,
                    background_spectrum=data["background_spectrum"],
                    background_dose_usv_h=float(meta["background_dose_usv_h"]),
                    spectrum_kernels={nu: data[f"spectrum_kernel_{i}"] for i, nu in enumerate(nuclides)},
                    dose_kernels={nu: data[f"dose_kernel_{i}"] for i, nu in enumerate(nuclides)},
                    count_scale=meta["count_scale"],
                    dose_noise=float(meta["dose_noise"]),
                    reference_sha256=str(meta.get("reference_sha256", "")),
                    diagnostics=dict(meta.get("diagnostics", {})),
                )
        except SynthgenError:
            raise
        except (
            KeyError,
            TypeError,
            ValueError,
            AttributeError,
            OverflowError,
            EOFError,
            RuntimeError,
            NotImplementedError,
            zipfile.BadZipFile,
            zlib.error,
        ):
            raise SynthgenError("Model file is not a valid synthgen model.") from None


def estimate_count_scale(spectra: np.ndarray) -> int:
    """Greatest common divisor of all counts; 1 for unscaled Poisson counts."""
    nonzero = spectra[spectra > 0]
    return int(np.gcd.reduce(nonzero)) if nonzero.size else 1


def estimate_dose_noise(dataset: Dataset, fitted_dose_usv_h: np.ndarray) -> tuple[float, str]:
    """Relative dose noise of one realisation.

    With a GeoTIFF, the CSV and raster are two independent realisations, so the
    noise is std(relative difference) / sqrt(2). Otherwise the fit residual is
    used, which also contains model error and therefore overestimates the noise.
    """
    raster = dataset.raster_at_points()
    csv = dataset.h10_sv_h
    if raster is not None:
        # Zero CSV doses and no-data pixels (NaN) carry no information about the relative noise.
        ok = (csv > 0) & np.isfinite(csv) & np.isfinite(raster)
        if not ok.any():
            raise SynthgenError("Reference dataset has no positive dose values to estimate the dose noise.")
        rel = (raster[ok] - csv[ok]) / csv[ok]
        return float(np.std(rel) / np.sqrt(2)), "csv_vs_geotiff"
    ok = fitted_dose_usv_h > 0
    if not ok.any():
        raise SynthgenError("Fitted dose is not positive anywhere, so the dose noise cannot be estimated.")
    rel = (csv[ok] * 1e6 - fitted_dose_usv_h[ok]) / fitted_dose_usv_h[ok]
    return float(np.std(rel)), "fit_residual"


def fit_kernels(
    dataset: Dataset, sources: list[PlacedSource], points: np.ndarray | None = None
) -> tuple[tuple[str, ...], np.ndarray, np.ndarray]:
    """Fit background and kernels by least squares; returns coefficient blocks.

    Row 0 is the background, followed by one block of len(NODES_M) rows per nuclide.
    """
    if not all(is_finite_number(s.strength) and s.strength > 0 for s in sources):
        raise SynthgenError("Reference source strengths must be positive.")
    nuclides = tuple(dict.fromkeys(s.nuclide for s in sources))
    sel = slice(None) if points is None else points
    design = _design(dataset.e[sel], dataset.n[sel], nuclides, sources)
    # Node support counts nearby spectra, so it must not scale with the source strengths.
    unit_sources = [dataclasses.replace(s, strength=1.0) for s in sources]
    weight = np.abs(_design(dataset.e[sel], dataset.n[sel], nuclides, unit_sources)).sum(axis=0)
    k = len(NODES_M)
    blocks = [np.arange(1 + b * k, 1 + (b + 1) * k) for b in range(len(nuclides))]
    # A node needs nearby points to be estimated. Dose is smooth, so any support
    # suffices; a spectral node resting on one or two Poisson spectra (typically
    # r < 1 m) is mostly noise. A weak node is tied to the nearest well-supported
    # node of the same kernel: both share one coefficient, so the observations of
    # the weak node still take part in the fit instead of biasing other terms.
    spec_tie, spec_free = _tie_matrix(weight >= MIN_SPECTRAL_NODE_WEIGHT, blocks)
    dose_tie, dose_free = _tie_matrix(weight > 1e-9, blocks)
    spectra = dataset.spectra[sel].astype(float)
    spec_design = design @ spec_tie
    spec_coef = spec_tie @ np.linalg.lstsq(spec_design, spectra, rcond=None)[0]
    dose_coef = dose_tie @ np.linalg.lstsq(design @ dose_tie, dataset.h10_sv_h[sel] * 1e6, rcond=None)[0]
    # Tie groups per kernel block: the row of the supported node each node is tied to.
    spec_groups = [spec_free[spec_tie[idx].argmax(axis=1)] for idx in blocks]
    dose_groups = [dose_free[dose_tie[idx].argmax(axis=1)] for idx in blocks]
    # One constrained pass: make each spectral kernel monotone and non-negative,
    # then refit the background and the other kernels with it fixed. Without the
    # refit, misfit that an unconstrained kernel absorbed (for example Cs-137
    # scatter in the Co-60 kernel about 20 m out, which causes rings around moved
    # sources) would be lost instead of being picked up by the kernel it belongs to.
    # The constraint treats each tie group as one unit, so tied nodes stay equal.
    for idx, groups in zip(blocks, spec_groups, strict=True):
        block = np.zeros(design.shape[1], dtype=bool)
        block[idx] = True
        spec_coef[block] = make_monotone(spec_coef[block], groups)
        free = ~(spec_tie[block].any(axis=0))
        residual = spectra - design[:, block] @ spec_coef[block]
        refit = spec_tie[:, free] @ np.linalg.lstsq(spec_design[:, free], residual, rcond=None)[0]
        spec_coef[~block] = refit[~block]
    for idx, spec_g, dose_g in zip(blocks, spec_groups, dose_groups, strict=True):
        spec_coef[idx] = make_monotone(spec_coef[idx], spec_g)
        dose_coef[idx] = make_monotone(dose_coef[idx], dose_g)
    return nuclides, spec_coef, dose_coef


def _tie_matrix(supported: np.ndarray, blocks: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Map full coefficients to free ones: unsupported nodes share the nearest supported node.

    Returns the tie matrix (full rows x free columns) and the row index of each free column.
    """
    supported = supported.copy()
    supported[0] = True  # Background.
    target = np.arange(len(supported))
    for number, idx in enumerate(blocks, start=1):
        have = idx[supported[idx]]
        if len(have) == 0:
            raise SynthgenError(f"No reference points near the sources of reference nuclide {number}.")
        for i in idx[~supported[idx]]:
            target[i] = have[np.argmin(np.abs(NODES_M[have - idx[0]] - NODES_M[i - idx[0]]))]
    free = np.nonzero(supported)[0]
    tie = np.zeros((len(supported), len(free)))
    tie[np.arange(len(supported)), np.searchsorted(free, target)] = 1.0
    return tie, free


def model_from_coefficients(
    nuclides: tuple[str, ...], spec_coef: np.ndarray, dose_coef: np.ndarray, count_scale: int, dose_noise: float
) -> KernelModel:
    k = len(NODES_M)
    return KernelModel(
        nuclides=nuclides,
        background_spectrum=np.clip(spec_coef[0], 0, None),
        background_dose_usv_h=max(0.0, float(dose_coef[0])),  # Least squares can undershoot zero.
        spectrum_kernels={nu: make_monotone(spec_coef[1 + i * k : 1 + (i + 1) * k]) for i, nu in enumerate(nuclides)},
        dose_kernels={nu: make_monotone(dose_coef[1 + i * k : 1 + (i + 1) * k]) for i, nu in enumerate(nuclides)},
        count_scale=count_scale,
        dose_noise=dose_noise,
    )


def learn_model(dataset: Dataset, sources: list[PlacedSource]) -> KernelModel:
    """Learn a kernel model from a reference dataset with known source positions."""
    if not sources:
        raise SynthgenError("At least one reference source is required.")
    if not all(is_nuclide_name(s.nuclide) for s in sources):
        raise SynthgenError("Reference sources must use nuclide names such as Cs-137.")
    nuclides, spec_coef, dose_coef = fit_kernels(dataset, sources)
    scale = estimate_count_scale(dataset.spectra)
    model = model_from_coefficients(nuclides, spec_coef, dose_coef, scale, 0.0)
    mean, dose, _ = model.expected(dataset.e, dataset.n, sources)
    noise, noise_method = estimate_dose_noise(dataset, dose)
    model = dataclasses.replace(model, dose_noise=noise)  # Re-runs validation on the finished model.
    model.reference_sha256 = dataset.sha256
    model.diagnostics = {
        "n_points": dataset.n_points,
        "spectrum_chi2_per_dof": float(pearson_chi2(dataset.spectra, mean, scale)),
        "dose_residual_rel_std": float(np.std((dataset.h10_sv_h * 1e6 - dose) / dose)),
        "dose_noise_method": noise_method,
    }
    # Candidates missing from the reference get analytical kernels (synthgen.templates); the reference fit and its
    # diagnostics above stay those of the learned kernels only.
    from synthgen.templates import add_template_nuclides

    return add_template_nuclides(model)


def pearson_chi2(observed: np.ndarray, mean: np.ndarray, count_scale: int, min_mean: float = 1e-6) -> float:
    """Mean Pearson chi2 per channel with variance count_scale * mean."""
    ok = mean > min_mean
    if not ok.any():
        return 0.0
    return float(((observed[ok] - mean[ok]) ** 2 / (count_scale * mean[ok])).mean())
