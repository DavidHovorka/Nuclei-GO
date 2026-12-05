"""Stepped colour scales with explicit RGBA colours, and transparent PNG overlays of grid fields.

Every raster overlay is coloured with a :class:`ColorScale`: a list of value bins, each with one RGBA colour.
A value ``v`` takes the colour of the bin with ``low <= v < high`` (``low`` ``None`` means minus infinity, ``high``
``None`` plus infinity). The same bins are written to ``manifest.json`` (:meth:`ColorScale.to_json`), so a viewer
without matplotlib colormaps (the iPad AR viewer) reproduces the colours exactly from the numbers.

* :data:`DOSE_SCALE` is FIXED and tied to dose rate thresholds that mean something for safety (natural background
  below 0.2 uSv/h, 1 / 10 / 100 uSv/h isodose levels). It never depends on the data, so the same colour means
  the same dose rate on every dataset.
* :func:`level_scale` builds the scale of a nuclide map from its contour levels: one single-hue ramp per
  nuclide (light to dark), values below the lowest level transparent.

Overlay PNGs have one pixel per grid node, north-up (first row is the northernmost grid row), so their extent
equals the GeoTIFF extent: half a grid step beyond the outermost nodes. Missing nodes are transparent.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from numbers import Integral
from pathlib import Path
from typing import Any

import numpy as np
from matplotlib import colormaps
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.image import imsave

RGBA = tuple[int, int, int, int]


@dataclass(frozen=True)
class ColorBin:
    low: float | None  # inclusive; None: minus infinity
    high: float | None  # exclusive; None: plus infinity
    rgba: RGBA  # 0-255; alpha 0 is fully transparent
    label: str


@dataclass(frozen=True)
class ColorScale:
    unit: str
    bins: tuple[ColorBin, ...]  # ascending and contiguous

    @property
    def breaks(self) -> list[float]:
        """Inner bin edges, ascending."""
        return [b.low for b in self.bins[1:] if b.low is not None]

    def index(self, values: np.ndarray) -> np.ndarray:
        """Bin index of every value (NaN gets the last bin; callers mask it)."""
        return np.searchsorted(np.asarray(self.breaks, dtype=float), values, side="right")

    def rgba(self, values: np.ndarray) -> np.ndarray:
        """``uint8`` RGBA of ``values`` (any shape + 4); NaN is fully transparent."""
        values = np.asarray(values, dtype=float)
        table = np.array([b.rgba for b in self.bins], dtype=np.uint8)
        out = table[self.index(np.nan_to_num(values, nan=-np.inf))]
        out[~np.isfinite(values)] = 0
        return out

    def mpl(self, opaque: bool = True) -> tuple[ListedColormap, BoundaryNorm]:
        """Colormap and norm over bin indices (see :meth:`index`) for matplotlib figures.

        Plot ``np.where(np.isfinite(v), scale.index(v), np.nan)``; every bin gets the same width on a colourbar,
        whose inner edges ``1 .. n - 1`` are labelled with :attr:`breaks`.
        """
        colors = [
            (*(c / 255 for c in b.rgba[:3]), (1.0 if opaque else b.rgba[3] / 255))
            if b.rgba[3] > 0
            else (1.0, 1.0, 1.0, 1.0 if opaque else 0.0)  # transparent bins show as white on a colourbar
            for b in self.bins
        ]
        cmap = ListedColormap(colors).with_extremes(bad=(0, 0, 0, 0))
        return cmap, BoundaryNorm(np.arange(len(self.bins) + 1) - 0.5, len(self.bins))

    def color_of(self, value: float) -> RGBA:
        if not math.isfinite(value):
            return (0, 0, 0, 0)
        return self.bins[int(self.index(np.array([value]))[0])].rgba

    def to_json(self) -> dict[str, Any]:
        return {
            "type": "stepped",
            "unit": self.unit,
            "rule": "a value v takes the rgba of the bin with low <= v < high; null low/high are unbounded; "
            "missing values are transparent",
            "bins": [{"low": b.low, "high": b.high, "rgba": list(b.rgba), "label": b.label} for b in self.bins],
        }


def _bins(breaks: list[float], colors: list[RGBA], unit: str, fmt: str = "{:g}") -> tuple[ColorBin, ...]:
    edges: list[float | None] = [None, *breaks, None]
    bins = []
    for low, high, rgba in zip(edges[:-1], edges[1:], colors, strict=True):
        if low is None and high is None:
            label = f"all values ({unit})"
        elif low is None:
            label = f"< {fmt.format(high)} {unit}"
        elif high is None:
            label = f">= {fmt.format(low)} {unit}"
        else:
            label = f"{fmt.format(low)}-{fmt.format(high)} {unit}"
        bins.append(ColorBin(low, high, rgba, label))
    return tuple(bins)


# Dose rate bins in uSv/h. Below 0.2 is natural background (typically 0.05-0.2 uSv/h in Czechia) and is drawn
# faint; 1 uSv/h is clearly above background; 10 and 100 uSv/h are the isodose levels of the assignment.
DOSE_BREAKS_USV_H = [0.2, 1.0, 2.0, 5.0, 10.0, 100.0]
DOSE_COLORS: list[RGBA] = [
    (26, 152, 80, 70),  # < 0.2       natural background, nearly transparent green
    (166, 217, 106, 150),  # 0.2-1    elevated background, light green
    (254, 224, 72, 190),  # 1-2       yellow
    (253, 141, 60, 205),  # 2-5       orange
    (227, 26, 28, 215),  # 5-10       red
    (153, 0, 13, 230),  # 10-100      dark red
    (110, 1, 107, 240),  # >= 100     purple
]
DOSE_SCALE = ColorScale(unit="uSv/h", bins=_bins(DOSE_BREAKS_USV_H, DOSE_COLORS, "uSv/h"))

# Single-hue ramps for nuclide maps, assigned by the nuclide's position in the configuration (never cycled
# within a map: every level of one nuclide has a shade of the same hue).
NUCLIDE_RAMPS = ("Blues", "Purples", "Greens", "Oranges", "Greys", "Reds")
LEVEL_ALPHA = (150, 230)  # alpha of the lowest and highest level


def level_scale(levels: list[float], unit: str, ramp_index: int) -> ColorScale:
    """Scale for contour ``levels``: transparent below the lowest level, then light to dark shades of one hue."""
    cmap = colormaps[NUCLIDE_RAMPS[ramp_index % len(NUCLIDE_RAMPS)]]
    n = len(levels)
    colors: list[RGBA] = [(0, 0, 0, 0)]
    for i in range(n):
        t = 0.4 + 0.55 * (i / (n - 1) if n > 1 else 0.5)
        alpha = LEVEL_ALPHA[0] + (LEVEL_ALPHA[1] - LEVEL_ALPHA[0]) * (i / (n - 1) if n > 1 else 0.5)
        r, g, b, _ = cmap(t)
        colors.append((round(r * 255), round(g * 255), round(b * 255), round(alpha)))
    return ColorScale(unit=unit, bins=_bins(list(levels), colors, unit, fmt="{:.4g}"))


def write_overlay_png(path: Path, values: np.ndarray, scale: ColorScale) -> None:
    """RGBA PNG with one pixel per grid node, north-up; ``values`` has row 0 south, NaN = transparent."""
    rgba = scale.rgba(np.asarray(values, dtype=float)[::-1])
    path.parent.mkdir(parents=True, exist_ok=True)
    imsave(path, rgba, format="png", metadata={"Software": "hotspots"})


def kml_color(rgba: RGBA, alpha: int | None = None) -> str:
    """KML colour ``aabbggrr`` in hex."""
    r, g, b, a = rgba
    channels = (r, g, b, a) if alpha is None else (r, g, b, a, alpha)
    for value in channels:
        if isinstance(value, bool) or not isinstance(value, Integral) or not 0 <= int(value) <= 255:
            raise ValueError(f"RGBA channel values must be integers in 0..255, got {value!r}")
    out_a = a if alpha is None else alpha
    return f"{int(out_a):02x}{int(b):02x}{int(g):02x}{int(r):02x}"
