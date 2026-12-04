"""Empirical radial kernel model learned from a reference dataset.

Model: for every point,
    mean_spectrum = background_spectrum + sum_k strength_k * K_nuclide(r_k)
    dose          = background_dose     + sum_k strength_k * D_nuclide(r_k)
where r_k is the horizontal distance to source k. Kernels are piecewise linear
in distance up to TAIL_START_M and follow a fixed physical falloff beyond it,
which keeps the background identifiable in the least-squares fit.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from synthgen.dataset import Dataset

FORMAT_VERSION = 1
NODES_M = np.array([0, 0.5, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 7, 8, 10, 12, 14, 17, 20.0])
TAIL_START_M = float(NODES_M[-1])
TAIL_MU_PER_M = 0.009  # Approximate air attenuation for 0.6 to 1.3 MeV photons.
TAIL_H_M = 2.0
MONOTONE_FROM_M = 1.0  # Inside a disc source, band spectra legitimately change shape.
MONOTONE_BAND_CHANNELS = 16  # 48 keV, roughly one photopeak FWHM at 662 keV.
MIN_SPECTRAL_NODE_WEIGHT = 2.0  # Summed interpolation weight, roughly "two spectra".
LIVE_TIME_S = 180.0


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


def decreasing_fit(values: np.ndarray) -> np.ndarray:
    """Least-squares non-increasing fit (pool adjacent violators)."""
    blocks: list[list[float]] = []  # [sum, count]
    for v in values:
        blocks.append([float(v), 1.0])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] < blocks[-1][0] / blocks[-1][1]:
            total, count = blocks.pop()
            blocks[-1][0] += total
            blocks[-1][1] += count
    return np.concatenate([np.full(int(c), s / c) for s, c in blocks])


def make_monotone(kernel: np.ndarray) -> np.ndarray:
    """Make the kernel non-increasing with distance beyond MONOTONE_FROM_M.

    Dose kernels (nodes,) are fitted directly. Spectral kernels (nodes x channels)
    are handled per energy band of MONOTONE_BAND_CHANNELS channels: the band total
    is fitted and the change is spread over the band's channels in proportion to
    their magnitude. For all-positive bands that is plain rescaling, which keeps
    the spectral shape; unlike rescaling it stays bounded when noisy channels of
    mixed sign nearly cancel. Fitting per band stops noise in one energy region
    (for example scatter from other sources) from distorting photopeaks elsewhere.
    Channels that are exactly zero (empty in every reference spectrum) stay zero;
    an all-zero node borrows the channel weights of the nearest inner node.
    Fitted totals are clipped at zero, which keeps them non-increasing.
    """
    out = np.array(kernel, dtype=float, copy=True)
    far = NODES_M >= MONOTONE_FROM_M
    if out.ndim == 1:
        out[far] = np.clip(decreasing_fit(out[far]), 0, None)
        return out
    for start in range(0, out.shape[1], MONOTONE_BAND_CHANNELS):
        band = out[far, start : start + MONOTONE_BAND_CHANNELS]
        delta = np.clip(decreasing_fit(band.sum(axis=1)), 0, None) - band.sum(axis=1)
        weights = None
        for i in range(len(band)):
            magnitude = np.abs(band[i])
            if magnitude.sum() > 0:
                weights = magnitude / magnitude.sum()
            if weights is not None:
                band[i] += delta[i] * weights
        out[far, start : start + MONOTONE_BAND_CHANNELS] = band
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

    @property
    def n_channels(self) -> int:
        return len(self.background_spectrum)

    def check_nuclide(self, nuclide: str) -> None:
        if nuclide not in self.nuclides:
            raise ValueError(f"Unsupported nuclide {nuclide!r}; this model supports: {', '.join(self.nuclides)}.")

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
        return np.clip(mean, 0, None), np.clip(dose, 1e-6, None), per_nuclide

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
        with np.load(path, allow_pickle=False) as data:
            meta = json.loads(str(data["meta"]))
            if meta.get("format_version") != FORMAT_VERSION:
                raise ValueError("Unsupported model format version.")
            if not np.array_equal(data["nodes_m"], NODES_M):
                raise ValueError("Model was built with different kernel nodes.")
            nuclides = tuple(meta["nuclides"])
            return cls(
                nuclides=nuclides,
                background_spectrum=data["background_spectrum"],
                background_dose_usv_h=float(meta["background_dose_usv_h"]),
                spectrum_kernels={nu: data[f"spectrum_kernel_{i}"] for i, nu in enumerate(nuclides)},
                dose_kernels={nu: data[f"dose_kernel_{i}"] for i, nu in enumerate(nuclides)},
                count_scale=int(meta["count_scale"]),
                dose_noise=float(meta["dose_noise"]),
                reference_sha256=meta.get("reference_sha256", ""),
                diagnostics=meta.get("diagnostics", {}),
            )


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
        rel = (raster - csv) / csv
        return float(np.std(rel) / np.sqrt(2)), "csv_vs_geotiff"
    rel = (csv * 1e6 - fitted_dose_usv_h) / fitted_dose_usv_h
    return float(np.std(rel)), "fit_residual"


def fit_kernels(
    dataset: Dataset, sources: list[PlacedSource], points: np.ndarray | None = None
) -> tuple[tuple[str, ...], np.ndarray, np.ndarray]:
    """Fit background and kernels by least squares; returns coefficient blocks.

    Row 0 is the background, followed by one block of len(NODES_M) rows per nuclide.
    """
    nuclides = tuple(dict.fromkeys(s.nuclide for s in sources))
    sel = slice(None) if points is None else points
    design = _design(dataset.e[sel], dataset.n[sel], nuclides, sources)
    weight = np.abs(design).sum(axis=0)
    # A node needs nearby points to be estimated. Dose is smooth, so any support
    # suffices; a spectral node resting on one or two Poisson spectra (typically
    # r < 1 m) is mostly noise, so it borrows the nearest well-supported node.
    dose_ok = weight > 1e-9
    spec_ok = weight >= MIN_SPECTRAL_NODE_WEIGHT
    dose_ok[0] = spec_ok[0] = True
    spectra = dataset.spectra[sel].astype(float)
    spec_coef = np.zeros((design.shape[1], spectra.shape[1]))
    dose_coef = np.zeros(design.shape[1])
    spec_coef[spec_ok], *_ = np.linalg.lstsq(design[:, spec_ok], spectra, rcond=None)
    dose_coef[dose_ok], *_ = np.linalg.lstsq(design[:, dose_ok], dataset.h10_sv_h[sel] * 1e6, rcond=None)
    k = len(NODES_M)
    blocks = [np.arange(1 + b * k, 1 + (b + 1) * k) for b in range(len(nuclides))]
    _fill_unsupported(spec_coef, spec_ok, blocks, nuclides)
    # One constrained pass: make each spectral kernel monotone, then refit the
    # background and the other kernels with it fixed. Without the refit, misfit
    # that an unconstrained kernel absorbed (for example Cs-137 scatter in the
    # Co-60 kernel about 20 m out, which causes rings around moved sources) would
    # be lost instead of being picked up by the kernel it belongs to.
    for idx in blocks:
        block = np.zeros(design.shape[1], dtype=bool)
        block[idx] = True
        spec_coef[block] = make_monotone(spec_coef[block])
        free = spec_ok & ~block
        residual = spectra - design[:, block] @ spec_coef[block]
        spec_coef[free], *_ = np.linalg.lstsq(design[:, free], residual, rcond=None)
        _fill_unsupported(spec_coef, spec_ok, blocks, nuclides)
    _fill_unsupported(dose_coef, dose_ok, blocks, nuclides)
    return nuclides, spec_coef, dose_coef


def _fill_unsupported(coef: np.ndarray, ok: np.ndarray, blocks: list[np.ndarray], nuclides: tuple[str, ...]) -> None:
    for name, idx in zip(nuclides, blocks, strict=True):
        have = idx[ok[idx]]
        if len(have) == 0:
            raise ValueError(f"No reference points near the {name} sources.")
        for i in idx[~ok[idx]]:
            coef[i] = coef[have[np.argmin(np.abs(have - i))]]


def model_from_coefficients(
    nuclides: tuple[str, ...], spec_coef: np.ndarray, dose_coef: np.ndarray, count_scale: int, dose_noise: float
) -> KernelModel:
    k = len(NODES_M)
    return KernelModel(
        nuclides=nuclides,
        background_spectrum=np.clip(spec_coef[0], 0, None),
        background_dose_usv_h=float(dose_coef[0]),
        spectrum_kernels={nu: make_monotone(spec_coef[1 + i * k : 1 + (i + 1) * k]) for i, nu in enumerate(nuclides)},
        dose_kernels={nu: make_monotone(dose_coef[1 + i * k : 1 + (i + 1) * k]) for i, nu in enumerate(nuclides)},
        count_scale=count_scale,
        dose_noise=dose_noise,
    )


def learn_model(dataset: Dataset, sources: list[PlacedSource]) -> KernelModel:
    """Learn a kernel model from a reference dataset with known source positions."""
    if not sources:
        raise ValueError("At least one reference source is required.")
    nuclides, spec_coef, dose_coef = fit_kernels(dataset, sources)
    scale = estimate_count_scale(dataset.spectra)
    model = model_from_coefficients(nuclides, spec_coef, dose_coef, scale, 0.0)
    mean, dose, _ = model.expected(dataset.e, dataset.n, sources)
    model.dose_noise, noise_method = estimate_dose_noise(dataset, dose)
    model.reference_sha256 = dataset.sha256
    model.diagnostics = {
        "n_points": dataset.n_points,
        "spectrum_chi2_per_dof": float(pearson_chi2(dataset.spectra, mean, scale)),
        "dose_residual_rel_std": float(np.std((dataset.h10_sv_h * 1e6 - dose) / dose)),
        "dose_noise_method": noise_method,
    }
    return model


def pearson_chi2(observed: np.ndarray, mean: np.ndarray, count_scale: int, min_mean: float = 1e-6) -> float:
    """Mean Pearson chi2 per channel with variance count_scale * mean."""
    ok = mean > min_mean
    return float(((observed[ok] - mean[ok]) ** 2 / (count_scale * mean[ok])).mean())
