"""Analytical kernels for candidate nuclides that the reference dataset does not contain (Co-57, Ir-192).

The learned kernels exist only for nuclides present in the reference survey (Cs-137, Co-60). A hidden dataset may
contain any candidate, so the pipeline has to be tested on the others too. Their kernels are built from the learned
ones and from approximate detector physics:

* **Photopeaks:** one Gaussian per gamma line, integrated over each channel, with the resolution measured on the
  reference data (FWHM 6.7 % at 662 keV, scaling with sqrt(E)), at the nominal line energy.
* **Peak amplitude and spatial profile:** the Co-60 kernel is the only point source in the reference, so its
  1332 keV photopeak count rate per node is the template. A line with emission probability ``y`` gets
  ``y * eff(E) / eff(1332 keV)`` times that rate, further reduced by the extra air attenuation of the lower energy
  over the slant distance to the detector. ``strength: 1`` therefore means the same number of decays as the
  reference Co-60 source.
* **Continuum:** the Compton continuum, backscatter and scatter of the Cs-137 kernel (its photopeak replaced by a
  straight line), stretched on the energy axis so that its Compton edge lands on the edge of the line. Its area is
  set by a peak-to-total ratio: the one measured for Cs-137 in the kernel, scaled with the energy dependence of the
  intrinsic peak-to-total ratio of a 2" x 2" NaI(Tl) crystal.
* **Dose:** the Co-60 dose kernel scaled by the ratio of the dose rate constants.

The detector tables are approximate literature values for a 2" x 2" NaI(Tl) crystal. The kernels are therefore
less faithful than the learned ones; they reproduce peak positions, widths, relative intensities and a plausible
continuum, which is what window-based and peak-fit analyses depend on.
"""

from __future__ import annotations

import math

import numpy as np
from scipy.special import erf

from synthgen.model import NODES_M, KernelModel

CHANNEL_KEV = 3.0  # Energy calibration of the task 4 format: channel k covers [3k, 3k + 3) keV.
FWHM_662_REL = 0.067  # Measured on the reference data (docs/dataset.md).
DETECTOR_HEIGHT_M = 1.05
ELECTRON_MASS_KEV = 511.0

# Gamma lines (keV) and emission probabilities per decay (ENSDF/DDEP), lines above 1 % only.
TEMPLATE_LINES: dict[str, tuple[tuple[float, float], ...]] = {
    "Co-57": ((122.06, 0.856), (136.47, 0.107)),
    "Ir-192": (
        (295.96, 0.287),
        (308.46, 0.300),
        (316.51, 0.828),
        (468.07, 0.478),
        (484.58, 0.032),
        (588.58, 0.045),
        (604.41, 0.082),
        (612.47, 0.053),
    ),
}
# H*(10) dose rate constant relative to Co-60 (Co-60 about 0.35, Ir-192 0.13, Co-57 0.025 mSv m^2 / (h GBq)).
DOSE_RATIO_TO_CO60 = {"Co-57": 0.07, "Ir-192": 0.37}

# Approximate intrinsic full-energy peak efficiency and peak-to-total ratio of a 2" x 2" NaI(Tl) crystal.
_TABLE_KEV = np.array([100.0, 200.0, 300.0, 500.0, 662.0, 1000.0, 1332.0, 2000.0])
_PEAK_EFFICIENCY = np.array([0.93, 0.75, 0.56, 0.37, 0.28, 0.19, 0.15, 0.10])
_PEAK_TO_TOTAL = np.array([0.93, 0.82, 0.70, 0.55, 0.48, 0.38, 0.31, 0.24])
# Mass attenuation coefficient of air (cm^2/g, NIST XCOM) times the density 1.205 kg/m^3, in 1/m.
_MU_AIR_PER_M = np.array([0.1541, 0.1233, 0.1067, 0.0870, 0.0776, 0.0636, 0.0555, 0.0445]) * 0.1205

CS137_KEV = 661.66
CO60_HIGH_KEV = 1332.49
# Peak and side bands (keV) that separate a photopeak from its continuum in a learned kernel.
_CS_BANDS = {"peak": (606.0, 720.0), "left": (510.0, 546.0), "right": (729.0, 765.0)}
_CO_BANDS = {"peak": (1269.0, 1395.0), "left": (1239.0, 1269.0), "right": (1527.0, 1587.0)}


def _loglog(energy_kev: float, values: np.ndarray) -> float:
    return float(np.exp(np.interp(np.log(energy_kev), np.log(_TABLE_KEV), np.log(values))))


def _linear(energy_kev: float, values: np.ndarray) -> float:
    return float(np.interp(energy_kev, _TABLE_KEV, values))


def compton_edge_kev(energy_kev: float) -> float:
    alpha = energy_kev / ELECTRON_MASS_KEV
    return energy_kev * 2 * alpha / (1 + 2 * alpha)


def fwhm_kev(energy_kev: float) -> float:
    return FWHM_662_REL * CS137_KEV * math.sqrt(energy_kev / CS137_KEV)


def channel_edges(n_channels: int) -> np.ndarray:
    return CHANNEL_KEV * np.arange(n_channels + 1, dtype=float)


def gaussian_peak(n_channels: int, energy_kev: float) -> np.ndarray:
    """Unit-area Gaussian photopeak integrated over every channel."""
    edges = channel_edges(n_channels)
    sigma = fwhm_kev(energy_kev) / (2 * math.sqrt(2 * math.log(2)))
    cdf = 0.5 * (1 + erf((edges - energy_kev) / (sigma * math.sqrt(2))))
    return np.diff(cdf)


def _band_mask(edges: np.ndarray, low: float, high: float) -> np.ndarray:
    return (edges[:-1] >= low) & (edges[1:] <= high)


def split_photopeak(spectrum: np.ndarray, bands: dict[str, tuple[float, float]]) -> tuple[float, np.ndarray]:
    """Net photopeak counts of ``spectrum`` and the spectrum with the peak replaced by a straight continuum."""
    edges = channel_edges(len(spectrum))
    centres = 0.5 * (edges[:-1] + edges[1:])
    peak, left, right = (_band_mask(edges, *bands[k]) for k in ("peak", "left", "right"))
    x0, x1 = centres[left].mean(), centres[right].mean()
    y0, y1 = spectrum[left].mean(), spectrum[right].mean()
    line = y0 + (y1 - y0) * (centres[peak] - x0) / (x1 - x0)
    continuum = spectrum.astype(float).copy()
    continuum[peak] = np.clip(line, 0, None)
    return float(spectrum[peak].sum() - continuum[peak].sum()), continuum


def continuum_shape(cs_spectrum: np.ndarray, line_kev: float) -> np.ndarray:
    """Unit-area continuum of a line at ``line_kev`` made from the Cs-137 continuum.

    The energy axis is mapped piecewise linearly so that 0, the Compton edge and the photopeak of the line land on
    0, the Compton edge and the photopeak of Cs-137 (the valley between edge and peak keeps its share). The density
    is multiplied by the slope of the mapping, so every segment keeps its fraction of the Cs-137 continuum.
    """
    _, continuum = split_photopeak(cs_spectrum, _CS_BANDS)
    edges = channel_edges(len(cs_spectrum))
    centres = 0.5 * (edges[:-1] + edges[1:])
    edge_line, edge_cs = compton_edge_kev(line_kev), compton_edge_kev(CS137_KEV)
    slope_low = edge_cs / edge_line
    slope_high = (CS137_KEV - edge_cs) / (line_kev - edge_line)
    source = np.where(centres <= edge_line, centres * slope_low, edge_cs + (centres - edge_line) * slope_high)
    jacobian = np.where(centres <= edge_line, slope_low, slope_high)
    shape = np.interp(source, centres, continuum) * jacobian
    shape[centres >= line_kev] = 0.0
    total = shape.sum()
    return shape / total if total > 0 else shape


def template_kernels(model: KernelModel, nuclide: str) -> tuple[np.ndarray, np.ndarray]:
    """Spectrum kernel (nodes x channels) and dose kernel (nodes) of ``nuclide`` built from the learned kernels."""
    co_kernel = model.spectrum_kernels["Co-60"]
    cs_kernel = model.spectrum_kernels["Cs-137"]
    n_channels = co_kernel.shape[1]
    co_sum = co_kernel.sum(axis=0)
    co_peak, _ = split_photopeak(co_sum, _CO_BANDS)
    peak_1332 = co_kernel.sum(axis=1) * (co_peak / co_sum.sum())  # photopeak counts per node
    cs_sum = cs_kernel.sum(axis=0)
    cs_peak, _ = split_photopeak(cs_sum, _CS_BANDS)
    cs_peak_to_total = cs_peak / cs_sum.sum()

    slant = np.sqrt(NODES_M**2 + DETECTOR_HEIGHT_M**2)
    mu_1332 = _loglog(CO60_HIGH_KEV, _MU_AIR_PER_M)
    eff_1332 = _loglog(CO60_HIGH_KEV, _PEAK_EFFICIENCY)
    kernel = np.zeros((len(NODES_M), n_channels))
    for energy, probability in TEMPLATE_LINES[nuclide]:
        amplitude = probability * _loglog(energy, _PEAK_EFFICIENCY) / eff_1332
        attenuation = np.exp(-(_loglog(energy, _MU_AIR_PER_M) - mu_1332) * slant)
        peak_counts = peak_1332 * amplitude * attenuation
        peak_to_total = min(
            0.95, cs_peak_to_total * _linear(energy, _PEAK_TO_TOTAL) / _linear(CS137_KEV, _PEAK_TO_TOTAL)
        )
        line_shape = gaussian_peak(n_channels, energy) + (1 / peak_to_total - 1) * continuum_shape(cs_sum, energy)
        kernel += np.outer(peak_counts, line_shape)
    dose = model.dose_kernels["Co-60"] * DOSE_RATIO_TO_CO60[nuclide]
    return np.clip(kernel, 0, None), dose


def add_template_nuclides(model: KernelModel) -> KernelModel:
    """Return ``model`` with analytical kernels for every template nuclide it does not already have.

    Needs learned Cs-137 and Co-60 kernels; without them the model is returned unchanged.
    """
    if not {"Cs-137", "Co-60"} <= set(model.nuclides):
        return model
    missing = [nu for nu in TEMPLATE_LINES if nu not in model.nuclides]
    if not missing:
        return model
    spectrum_kernels = dict(model.spectrum_kernels)
    dose_kernels = dict(model.dose_kernels)
    for nuclide in missing:
        spectrum_kernels[nuclide], dose_kernels[nuclide] = template_kernels(model, nuclide)
    diagnostics = dict(model.diagnostics)
    diagnostics["template_nuclides"] = sorted(set(diagnostics.get("template_nuclides", [])) | set(missing))
    return KernelModel(
        nuclides=(*model.nuclides, *missing),
        background_spectrum=model.background_spectrum,
        background_dose_usv_h=model.background_dose_usv_h,
        spectrum_kernels=spectrum_kernels,
        dose_kernels=dose_kernels,
        count_scale=model.count_scale,
        dose_noise=model.dose_noise,
        reference_sha256=model.reference_sha256,
        diagnostics=diagnostics,
    )
