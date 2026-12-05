"""Gaussian smoothing of grid fields that may contain missing nodes.

Missing nodes (NaN) are handled by normalised convolution: the smoothed value is ``(k * (v m)) / (k * m)``,
where ``m`` is 1 at measured nodes and 0 elsewhere and ``k`` is a Gaussian kernel with its own sigma along each
axis (grids may have different steps east and north). Outside the survey area the kernel sees zeros with zero
weight, so edges are normalised the same way instead of being padded with copies of the edge row.

Smoothed values are returned only at measured nodes; missing nodes stay NaN, so smoothing never fills a gap with
values the survey did not measure.
"""

from __future__ import annotations

import math

import numpy as np
from scipy.ndimage import correlate1d

TRUNCATE = 4.0  # kernel radius in sigmas


def _validate(sigma_m: float, step_m: tuple[float, float]) -> None:
    if not math.isfinite(sigma_m):
        raise ValueError("sigma_m must be finite")
    if len(step_m) != 2 or not all(math.isfinite(s) and s > 0 for s in step_m):
        raise ValueError("step_m must contain finite positive values")


def sigma_px(sigma_m: float, step_m: tuple[float, float]) -> tuple[float, float]:
    """Kernel sigma in grid cells as (rows, cols), i.e. (north, east), for a step given as (east, north)."""
    _validate(sigma_m, step_m)
    return sigma_m / step_m[1], sigma_m / step_m[0]


def _kernel(sigma: float) -> np.ndarray:
    radius = int(TRUNCATE * sigma + 0.5)
    x = np.arange(-radius, radius + 1, dtype=float)
    k = np.exp(-0.5 * (x / sigma) ** 2)
    return k / k.sum()


def _filter(values: np.ndarray, kernels: tuple[np.ndarray, np.ndarray]) -> np.ndarray:
    out = correlate1d(values, kernels[0], axis=0, mode="constant", cval=0.0)
    return correlate1d(out, kernels[1], axis=1, mode="constant", cval=0.0)


def smooth(values: np.ndarray, sigma_m: float, step_m: tuple[float, float]) -> np.ndarray:
    """Gaussian-smoothed copy of ``values`` (2-D, row 0 south); NaN marks missing nodes.

    ``sigma_m <= 0`` returns ``values`` itself.
    """
    _validate(sigma_m, step_m)
    if sigma_m <= 0:
        return values
    kernels = tuple(_kernel(s) for s in sigma_px(sigma_m, step_m))
    measured = np.isfinite(values)
    weights = _filter(measured.astype(float), kernels)
    total = _filter(np.where(measured, values, 0.0), kernels)
    out = np.full(values.shape, np.nan)
    np.divide(total, weights, out=out, where=measured & (weights > 0))
    return out


def smooth_variance(variance: np.ndarray, sigma_m: float, step_m: tuple[float, float]) -> np.ndarray:
    """Variance of :func:`smooth` of independent node values with the given ``variance`` (NaN: missing).

    With normalised weights ``k_i / sum(k)`` the variance is ``sum(k_i^2 var_i) / sum(k)^2``. Use
    ``sqrt(smooth_variance(sigma**2, ...))`` for the standard deviation of a smoothed map.
    """
    _validate(sigma_m, step_m)
    if sigma_m <= 0:
        return variance
    kernels = tuple(_kernel(s) for s in sigma_px(sigma_m, step_m))
    measured = np.isfinite(variance)
    weights = _filter(measured.astype(float), kernels)
    squared = _filter(np.where(measured, variance, 0.0), (kernels[0] ** 2, kernels[1] ** 2))
    out = np.full(variance.shape, np.nan)
    np.divide(squared, weights**2, out=out, where=measured & (weights > 0))
    return out
