"""Per-nuclide presence verdicts (level 2) shared by the spectra, maps and export steps.

Contract (used by the pipeline through ``Context.verdicts``):

* :func:`compute_verdicts` returns one :class:`NuclideVerdict` for every nuclide in ``config.nuclides``, keyed by
  name, in configuration order.
* ``present`` from the configuration wins: ``present: true`` / ``false`` gives ``method == "config"``.
  ``present: auto`` gives ``method == "auto"`` and the detector decides.
* The detector always runs, also for configured nuclides, so ``score`` and ``details`` show what the automatic
  verdict would have been (``details["auto_present"]``).
* ``score`` is the detection statistic in standard deviations (``None`` when it cannot be computed, e.g. no
  measured nodes); ``details`` is a flat JSON-serialisable dict (no NaN or infinity) for nuclides.json.
* A verdict never suppresses a map: maps are written for every configured nuclide, with the verdict attached.

The detector here is a PLACEHOLDER (``DETECTOR``) so the pipeline runs end to end. Phase 2a replaces
:func:`detect` with the real automatic identification; it must keep the signature and the meaning of ``score``
(larger means stronger evidence, compared with ``spectra.detection_z``).

Placeholder method: the net count rate map is smoothed with ``spectra.detection_smoothing_sigma_m``; the score
is the largest excess of the smoothed map over its median, in units of the larger of its counting-statistics
standard deviation and its robust spatial scatter (MAD). It ignores spectral shape, line ratios and cross-talk
from other nuclides.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np

from .config import Config, NuclideConfig, SpectraConfig
from .dataset import SurveyGrid
from .smoothing import smooth, smooth_variance
from .spectra import NetRate, nuclide_net_rate

DETECTOR = "placeholder-max-smoothed-z"


@dataclass(frozen=True)
class NuclideVerdict:
    name: str
    present: bool
    method: Literal["config", "auto"]
    score: float | None  # detection statistic in standard deviations
    details: dict[str, Any] = field(default_factory=dict)


def _finite(value: float, digits: int = 3) -> float | None:
    return round(float(value), digits) if math.isfinite(value) else None


def detect(
    grid: SurveyGrid, nuclide: NuclideConfig, rate: NetRate, spectra: SpectraConfig
) -> tuple[float | None, dict[str, Any]]:
    """PLACEHOLDER detector: returns ``(score, details)``. Replaced in phase 2a."""
    sigma_m = spectra.detection_smoothing_sigma_m
    smoothed = smooth(rate.cps, sigma_m, grid.step_m)
    sd = np.sqrt(smooth_variance(rate.sigma_cps**2, sigma_m, grid.step_m))
    usable = np.isfinite(smoothed) & np.isfinite(sd) & (sd > 0)
    if not usable.any():
        return None, {"detector": DETECTOR}
    background = float(np.median(smoothed[usable]))
    # Spatial scatter beyond counting statistics (e.g. cross-talk from other nuclides) widens the noise.
    scatter = 1.4826 * float(np.median(np.abs(smoothed[usable] - background)))
    z = (smoothed[usable] - background) / np.maximum(sd[usable], scatter)
    best = int(np.argmax(z))
    return _finite(z[best], 2), {
        "detector": DETECTOR,
        "background_cps": _finite(background),
        "max_smoothed_cps": _finite(smoothed[usable][best]),
    }


def compute_verdicts(
    grid: SurveyGrid, config: Config, rates: dict[str, NetRate] | None = None
) -> dict[str, NuclideVerdict]:
    """Verdicts for all configured nuclides. ``rates`` may supply precomputed net count rates by name."""
    verdicts = {}
    for nuclide in config.nuclides:
        rate = (rates or {}).get(nuclide.name) or nuclide_net_rate(grid, nuclide, config.spectrum)
        score, details = detect(grid, nuclide, rate, config.spectra)
        auto_present = score is not None and score >= config.spectra.detection_z
        details = {**details, "auto_present": auto_present, "threshold_z": config.spectra.detection_z}
        if nuclide.present is None:
            verdicts[nuclide.name] = NuclideVerdict(nuclide.name, auto_present, "auto", score, details)
        else:
            verdicts[nuclide.name] = NuclideVerdict(nuclide.name, nuclide.present, "config", score, details)
    return verdicts
