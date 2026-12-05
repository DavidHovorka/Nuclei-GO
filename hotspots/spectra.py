"""Energy axis and window-based net counts of gamma spectra.

Energy calibration (``spectrum`` section of the configuration): channel ``k`` covers
``[offset + k * width, offset + (k + 1) * width)`` keV. :func:`channel_edges_kev` returns the ``n + 1`` edges.

Net counts in an :class:`~hotspots.config.EnergyWindow` are the counts in the peak range minus a continuum that
is interpolated linearly between the centres of the left and right side bands and scaled to the number of peak
channels. Only channels lying wholly inside a range are used. All windows of a nuclide are summed.

Every estimate is a fixed linear combination of channel counts, ``net = sum_c w_c N_c`` (see
:func:`window_weights`). Its variance is ``q * sum_c w_c^2 N_c``, where ``q`` is the count quantum
(:meth:`~hotspots.dataset.SurveyGrid.count_scale_factor`): the provided spectra are integer multiples of 6, so a
channel with ``N`` counts has a variance of about ``6 N`` rather than the Poisson ``N``. For non-overlapping
bands this equals the textbook ``p + (n_p w_l / n_l)^2 l + (n_p w_r / n_r)^2 r``; a side band shared by two
windows (the valley between two lines) is counted once with its combined weight, so the covariance is included.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from .config import ConfigError, EnergyWindow, NuclideConfig, SpectrumConfig
from .dataset import SurveyGrid

EDGE_TOLERANCE_KEV = 1e-6
REFERENCE_FWHM_KEV = 662.0  # energy at which spectrum.fwhm_662_rel is given


def channel_edges_kev(n_channels: int, spectrum: SpectrumConfig) -> np.ndarray:
    """Channel edges in keV, shape ``(n_channels + 1,)``; channel ``k`` spans ``edges[k]`` to ``edges[k + 1]``."""
    return spectrum.offset_kev + spectrum.channel_width_kev * np.arange(n_channels + 1, dtype=float)


def channel_centres_kev(n_channels: int, spectrum: SpectrumConfig) -> np.ndarray:
    edges = channel_edges_kev(n_channels, spectrum)
    return 0.5 * (edges[:-1] + edges[1:])


def fwhm_kev(energy_kev: float | np.ndarray, fwhm_662_rel: float) -> float | np.ndarray:
    """Detector FWHM in keV, scaling with ``sqrt(E)`` from the relative FWHM at 662 keV."""
    energy = np.asarray(energy_kev, dtype=float)
    result = fwhm_662_rel * REFERENCE_FWHM_KEV * np.sqrt(np.clip(energy, 0.0, None) / REFERENCE_FWHM_KEV)
    return float(result) if result.ndim == 0 else result


def band_mask(edges_kev: np.ndarray, low: float, high: float) -> np.ndarray:
    """Channels lying wholly inside ``[low, high]`` keV."""
    return (edges_kev[:-1] >= low - EDGE_TOLERANCE_KEV) & (edges_kev[1:] <= high + EDGE_TOLERANCE_KEV)


def band_counts(counts: np.ndarray, edges_kev: np.ndarray, low: float, high: float) -> tuple[np.ndarray, int]:
    """Counts summed over the channels wholly inside ``[low, high]`` (last axis of ``counts``) and their number."""
    mask = band_mask(edges_kev, low, high)
    return counts[..., mask].sum(axis=-1), int(mask.sum())


def window_weights(edges_kev: np.ndarray, windows: Sequence[EnergyWindow], label: str = "windows") -> np.ndarray:
    """Per-channel weights ``w`` such that the net counts of ``windows`` are ``counts @ w``.

    ``label`` names the configuration key in the error raised when a range contains no whole channel.
    """
    centres = 0.5 * (edges_kev[:-1] + edges_kev[1:])
    weights = np.zeros(edges_kev.size - 1)
    for i, window in enumerate(windows):
        masks = []
        for part in ("peak", "left", "right"):
            mask = band_mask(edges_kev, *getattr(window, part))
            if not mask.any():
                raise ConfigError(f"'{label}[{i}].{part}' contains no whole spectrum channel")
            masks.append(mask)
        peak, left, right = masks
        n_peak, n_left, n_right = (int(m.sum()) for m in masks)
        centre_peak, centre_left, centre_right = (float(centres[m].mean()) for m in masks)
        if abs(centre_right - centre_left) <= EDGE_TOLERANCE_KEV:
            raise ConfigError(f"'{label}[{i}]' left and right side bands have the same centre")
        # Linear interpolation of the per-channel continuum level to the peak centre.
        w_left = (centre_right - centre_peak) / (centre_right - centre_left)
        w_right = 1.0 - w_left
        weights[peak] += 1.0
        weights[left] -= n_peak * w_left / n_left
        weights[right] -= n_peak * w_right / n_right
    return weights


@dataclass(frozen=True)
class NetCounts:
    net: np.ndarray  # net counts (any shape; the channel axis is summed out)
    sigma: np.ndarray  # one standard deviation of ``net``


def window_net(
    counts: np.ndarray,
    edges_kev: np.ndarray,
    windows: Sequence[EnergyWindow],
    count_quantum: int = 1,
    label: str = "windows",
) -> NetCounts:
    """Net counts and their uncertainty for spectra ``counts`` (channels on the last axis)."""
    weights = window_weights(edges_kev, windows, label)
    used = weights != 0  # only these channels are copied, not the whole spectrum
    sub = np.asarray(counts)[..., used].astype(float)
    net = sub @ weights[used]
    variance = sub @ (weights[used] ** 2)
    return NetCounts(net=net, sigma=np.sqrt(count_quantum * np.clip(variance, 0.0, None)))


@dataclass(frozen=True)
class NetRate:
    """Net count rate on the survey grid (row 0 south); NaN at missing nodes."""

    cps: np.ndarray  # (nrows, ncols)
    sigma_cps: np.ndarray  # (nrows, ncols), one standard deviation


def net_rate(
    grid: SurveyGrid, windows: Sequence[EnergyWindow], spectrum: SpectrumConfig, label: str = "windows"
) -> NetRate:
    """Net count rate in counts per second at every grid node for the sum of ``windows``."""
    edges = channel_edges_kev(grid.n_channels, spectrum)
    result = window_net(grid.counts, edges, windows, grid.count_scale_factor(), label)
    cps = np.where(grid.valid, result.net / spectrum.live_time_s, np.nan)
    sigma = np.where(grid.valid, result.sigma / spectrum.live_time_s, np.nan)
    return NetRate(cps=cps, sigma_cps=sigma)


def nuclide_net_rate(grid: SurveyGrid, nuclide: NuclideConfig, spectrum: SpectrumConfig) -> NetRate:
    """Net count rate of ``nuclide`` (sum of its windows) at every grid node."""
    return net_rate(grid, nuclide.windows, spectrum, label=f"nuclides.{nuclide.name}.windows")
