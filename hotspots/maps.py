"""Level 3: net count rate maps of every configured nuclide.

For each nuclide (whatever its verdict, so a missed detection never means a missing map):

1. ``<nuclide>_cps.tif``: the raw net count rate per grid node (continuum-subtracted window counts per second,
   :mod:`hotspots.spectra`), unsmoothed, NaN at missing nodes.
2. The map is smoothed with a Gaussian of ``maps.smoothing_sigma_m`` (or the nuclide's own value), separately per
   axis in metres (:mod:`hotspots.smoothing`).
3. The far-field **baseline** is subtracted: the half-sample mode (Bickel and Fruehwirth) of the smoothed map
   over all measured nodes, i.e. the value around which most nodes cluster. Window net rates are not exactly zero
   on pure background (the continuum under a peak is not exactly linear; e.g. the Ir-192 window gives about
   -1.2 cps everywhere on the provided data), and the mode finds that offset even when hotspots raise a large
   part of the area (a median would not: Cs-137 sources raise half of the provided survey above 30 cps) or
   cross-talk lowers part of it (Cs-137 pushes the Ir-192 window strongly negative around its hotspots). For a
   strong, wide field the baseline contains the far tails of that field. Contour levels, the PNG overlay and the
   figure refer to this **excess above the baseline**; ``baseline_cps`` is stored with them.
4. The **noise** of the smoothed map is the median counting-statistics standard deviation of the smoothed map
   over measured nodes, ``sqrt(smooth_variance(sigma^2))`` with the count quantum included and scaled by the
   over-dispersion factor of the map, i.e. the noise of a background node after smoothing. It is never below the
   noise of a single count quantum at every node after the same smoothing: a node with no counts in the window has
   zero computed variance, so on a survey whose background windows are mostly empty the median would be zero and
   no automatic level could be placed, hiding even a clearly detected source.
5. **Levels** (``maps.levels_cps: auto``): a 1-2-5 series starting at the first value at or above
   ``maps.auto_min_sigma`` x noise and ending at the maximum of the smoothed excess (at most
   :data:`MAX_LEVELS` levels; the series is thinned to 1-10 or decades for strong sources). The lowest level is
   kept even when no node reaches it, so an absent nuclide gets an empty contour set with its threshold on
   record. A list in ``maps.levels_cps`` is used as given (in cps above the baseline).
6. **Noise islands**: connected groups of nodes (8-connected) at or above the lowest level are removed (lowered
   below the lowest level before contouring) when their area (nodes x cell area) is below
   ``maps.min_polygon_area_m2`` or, in ``auto`` mode, when no node in them reaches ``maps.auto_min_sigma`` in its
   *local* significance (smoothed excess / local smoothed standard deviation). Working on nodes ties the area
   threshold to the grid: an island is always at least one cell, so on a coarse grid a single noisy node is still
   removed. The local test removes blobs where the far-field noise underestimates the local one, e.g. residual
   cross-talk at a strong hotspot of another nuclide (Co-57 window at the Cs-137 hotspot: 7 cps, but only 3.8
   local standard deviations). With explicit ``maps.levels_cps`` only the area threshold applies (and
   ``min_polygon_area_m2: 0`` disables island removal completely). Higher levels lie inside lower ones, so they
   disappear together with their island.
7. **Spectral confirmation** (``maps.confirm_islands``): every remaining island is checked with the spectral test
   of the verdict (:func:`hotspots.verdicts.spectral_test` at its strongest node): the summed spectrum around it
   minus the cold background must show the nuclide's photopeaks at ``spectra.detection_z``. An island without
   them is cross-talk of another nuclide (window maps cannot tell a peak from a curved continuum, e.g. the Co-57
   window around a Co-60 source ten times stronger than the provided one) and is lowered like a noise island. Up
   to five local maxima per island are tested, so a real source sharing an island with such a residual survives.
8. Filled contour polygons (``z >= level``) come from :func:`hotspots.isolines.filled_polygons` and are written
   as RFC 7946 GeoJSON in WGS 84 with property ``level_cps``.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from scipy.ndimage import label, maximum_filter

from .colors import ColorScale, level_scale
from .config import Config, NuclideConfig
from .dataset import SurveyGrid
from .geo import feature_collection, polygon_to_lonlat, to_lonlat_transformer
from .isolines import LevelResult, compute_isolines
from .smoothing import smooth, smooth_variance
from .spectra import NetRate
from .verdicts import NuclideVerdict, overdispersion

MAX_LEVELS = 10
UNIT = "counts/s"
QUANTITY = "net count rate above the far-field baseline (smoothed)"


@dataclass
class NuclideMap:
    name: str
    raw_cps: np.ndarray  # (nrows, ncols), row 0 south, NaN at missing nodes
    excess_cps: np.ndarray  # smoothed minus baseline
    contoured_cps: np.ndarray  # excess with noise islands lowered below the lowest level
    baseline_cps: float
    noise_cps: float
    smoothing_sigma_m: float
    levels: list[float]
    levels_source: str  # "auto" or "config"
    results: list[LevelResult]
    islands_removed: int
    verdict: NuclideVerdict
    scale: ColorScale

    @property
    def levels_reached(self) -> list[float]:
        return [r.level_usv_h for r in self.results if r.polygons]

    @property
    def max_excess_cps(self) -> float | None:
        finite = self.excess_cps[np.isfinite(self.excess_cps)]
        return float(finite.max()) if finite.size else None

    def properties(self) -> dict[str, Any]:
        """Properties shared by every feature of the GeoJSON (and its collection-level metadata)."""
        return {
            "nuclide": self.name,
            "present": self.verdict.present,
            "verdict_method": self.verdict.method,
            "verdict_score": _round(self.verdict.score, 3),
            "quantity": QUANTITY,
            "unit": UNIT,
            "baseline_cps": _round(self.baseline_cps, 4),
            "noise_cps": _round(self.noise_cps, 4),
            "smoothing_sigma_m": self.smoothing_sigma_m,
            "levels_source": self.levels_source,
        }


def _round(value: float | None, digits: int) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return round(float(value), digits)


def _nice_series(start: float, top: float, mantissas: tuple[float, ...], decade_step: int) -> list[float]:
    """Values ``m * 10^k`` (``m`` in ``mantissas``, ``k`` a multiple of ``decade_step`` above the first) from the
    first one at or above ``start`` up to ``top``; always at least one value when representable."""
    exponent = math.floor(math.log10(start))
    values: list[float] = []
    k = exponent
    while k <= 308:
        for m in mantissas:
            value = float(f"{m * 10.0**k:.6g}")
            if not math.isfinite(value):
                return values
            if value < start * (1 - 1e-9):
                continue
            if values and value > top:
                return values
            values.append(value)
        k += decade_step if values else 1
    return values


def auto_levels(noise: float, top: float, min_sigma: float) -> list[float]:
    """1-2-5 levels from ``min_sigma * noise`` to ``top`` (see the module docstring)."""
    if not (math.isfinite(noise) and noise > 0 and math.isfinite(min_sigma) and min_sigma > 0 and math.isfinite(top)):
        return []
    start = min_sigma * noise
    if not (math.isfinite(start) and start > 0):
        return []
    for mantissas, decade_step in (((1, 2, 5), 1), ((1, 3), 1), ((1,), 1), ((1,), 2)):
        levels = _nice_series(start, top, mantissas, decade_step)
        if len(levels) <= MAX_LEVELS:
            return levels
    return levels[:MAX_LEVELS]


def half_sample_mode(values: np.ndarray) -> float:
    """Half-sample mode of finite ``values``: repeatedly keep the densest half (shortest interval holding half
    of the sorted values) until at most three values remain."""
    x = np.sort(values[np.isfinite(values)])
    if not x.size:
        return math.nan
    while x.size > 3:
        half = (x.size + 1) // 2
        widths = x[half - 1 :] - x[: x.size - half + 1]
        start = int(np.argmin(widths))
        x = x[start : start + half]
    if x.size == 3:
        left, right = x[1] - x[0], x[2] - x[1]
        if left < right:
            return float((x[0] + x[1]) / 2)
        if right < left:
            return float((x[1] + x[2]) / 2)
        return float(x[1])
    return float(x.mean())


def baseline_and_noise(smoothed: np.ndarray, smoothed_sd: np.ndarray) -> tuple[float, float]:
    """Far-field baseline (half-sample mode) and the median standard deviation of the smoothed map."""
    sd = smoothed_sd[np.isfinite(smoothed) & np.isfinite(smoothed_sd)]
    return half_sample_mode(smoothed), float(np.median(sd)) if sd.size else math.nan


def _single_count_noise(grid: SurveyGrid, config: Config, rate: NetRate, sigma_m: float) -> float:
    """Median smoothed standard deviation of one count quantum per node (the floor of the map noise)."""
    quantum_cps = grid.count_scale_factor() / config.spectrum.live_time_s
    variance = np.where(np.isfinite(rate.cps), quantum_cps**2, np.nan)
    floor = np.sqrt(smooth_variance(variance, sigma_m, grid.step_m)) * overdispersion(rate)
    floor = floor[np.isfinite(floor)]
    return float(np.median(floor)) if floor.size else 0.0


def remove_islands(
    values: np.ndarray,
    sd: np.ndarray,
    level: float,
    min_area_m2: float,
    min_sigma: float,
    step_m: tuple[float, float],
) -> tuple[np.ndarray, int]:
    """Lower noise islands of ``values >= level`` below ``level`` (see the module docstring, step 6).

    An island is an 8-connected group of nodes at or above ``level`` that covers less than ``min_area_m2`` or
    whose largest local significance ``values / sd`` stays below ``min_sigma``.
    """
    above = np.nan_to_num(values, nan=-np.inf) >= level
    labels, count = label(above, structure=np.ones((3, 3), dtype=int))
    if not count:
        return values, 0
    min_nodes = math.ceil(min_area_m2 / (step_m[0] * step_m[1]) - 1e-9)
    sizes = np.bincount(labels.ravel(), minlength=count + 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        z = np.where(above & (sd > 0), values / sd, np.where(above & (sd == 0) & (values > 0), np.inf, -np.inf))
    peak_z = np.full(count + 1, -np.inf)
    np.maximum.at(peak_z, labels.ravel(), z.ravel())
    drop_ids = np.flatnonzero((sizes < min_nodes) | (peak_z < min_sigma))
    drop_ids = drop_ids[drop_ids > 0]
    if not drop_ids.size:
        return values, 0
    out = values.copy()
    drop = np.isin(labels, drop_ids)
    out[drop] = np.minimum(out[drop], level / 2 if level > 0 else level - 1.0)
    return out, int(drop_ids.size)


MAX_PEAKS_PER_ISLAND = 5  # local maxima tested per island; one confirmed maximum keeps the island


def confirm_islands(
    values: np.ndarray,
    level: float,
    confirm: Callable[[tuple[int, int]], float],
    min_z: float,
    radius_px: tuple[int, int] = (2, 2),
) -> tuple[np.ndarray, int]:
    """Lower every island of ``values >= level`` none of whose local maxima passes the spectral test ``confirm``.

    Every island is tested (there is no budget: an untested island is not evidence of absence). Up to
    ``MAX_PEAKS_PER_ISLAND`` local maxima per island are tested, strongest first and more than ``radius_px`` apart
    (a flat plateau counts once), because a real source can share an island with a stripping residual next to a
    strong source, whose higher maximum fails the test.
    """
    above = np.nan_to_num(values, nan=-np.inf) >= level
    labels, count = label(above, structure=np.ones((3, 3), dtype=int))
    if not count:
        return values, 0
    filled = np.where(above, values, -np.inf)
    size = (2 * radius_px[0] + 1, 2 * radius_px[1] + 1)
    local = above & (filled == maximum_filter(filled, size=size, mode="constant", cval=-np.inf))
    rows, cols = np.nonzero(local)
    order = np.argsort(-filled[rows, cols], kind="stable")
    peaks: dict[int, list[tuple[int, int]]] = {island: [] for island in range(1, count + 1)}
    for i in order:
        node = (int(rows[i]), int(cols[i]))
        chosen = peaks[int(labels[node])]
        if len(chosen) >= MAX_PEAKS_PER_ISLAND:
            continue
        if any(abs(node[0] - r) <= radius_px[0] and abs(node[1] - c) <= radius_px[1] for r, c in chosen):
            continue  # same plateau or the shoulder of a maximum already chosen
        chosen.append(node)
    drop = []
    for island, chosen in peaks.items():
        if not chosen:  # its maximum lies within the window of a higher neighbouring island
            flat = int(np.argmax(np.where(labels == island, filled, -np.inf)))
            chosen.append(tuple(int(v) for v in np.unravel_index(flat, values.shape)))
        zs = [confirm(node) for node in chosen]
        if not any(math.isfinite(z) and z >= min_z for z in zs):
            drop.append(island)
    if not drop:
        return values, 0
    out = values.copy()
    mask = np.isin(labels, drop)
    out[mask] = np.minimum(out[mask], level / 2 if level > 0 else level - 1.0)
    return out, len(drop)


def compute_nuclide_map(
    grid: SurveyGrid,
    config: Config,
    nuclide: NuclideConfig,
    rate: NetRate,
    verdict: NuclideVerdict,
    ramp_index: int = 0,
    confirm: Callable[[tuple[int, int]], float] | None = None,
) -> NuclideMap:
    """Map of one nuclide (module docstring). ``confirm`` returns the spectral significance of the nuclide at a node;
    with ``maps.confirm_islands`` every contour island must reach ``spectra.detection_z`` in it."""
    sigma_m = config.map_smoothing_sigma_m(nuclide)
    smoothed = smooth(rate.cps, sigma_m, grid.step_m)
    sd = np.sqrt(smooth_variance(rate.sigma_cps**2, sigma_m, grid.step_m)) * overdispersion(rate)
    baseline, noise = baseline_and_noise(smoothed, sd)
    noise = max(noise, _single_count_noise(grid, config, rate, sigma_m)) if math.isfinite(noise) else noise
    excess = smoothed - baseline if math.isfinite(baseline) else smoothed
    finite = excess[np.isfinite(excess)]
    top = float(finite.max()) if finite.size else math.nan

    if config.maps.levels_cps == "auto":
        levels = auto_levels(noise, top, config.maps.auto_min_sigma) if math.isfinite(top) else []
        source = "auto"
    else:
        levels = list(config.maps.levels_cps)
        source = "config"

    contoured, islands = excess, 0
    if levels and (source == "auto" or config.maps.min_polygon_area_m2 > 0):
        min_sigma = config.maps.auto_min_sigma if source == "auto" else -math.inf
        contoured, islands = remove_islands(
            excess, sd, levels[0], config.maps.min_polygon_area_m2, min_sigma, grid.step_m
        )
    if levels and confirm is not None and config.maps.confirm_islands:
        east, north = grid.step_m
        radius = (max(1, math.ceil(2 * sigma_m / north)), max(1, math.ceil(2 * sigma_m / east)))
        contoured, unconfirmed = confirm_islands(contoured, levels[0], confirm, config.spectra.detection_z, radius)
        islands += unconfirmed
    results = compute_isolines(grid.easting, grid.northing, contoured, tuple(levels))
    return NuclideMap(
        name=nuclide.name,
        raw_cps=rate.cps,
        excess_cps=excess,
        contoured_cps=contoured,
        baseline_cps=baseline,
        noise_cps=noise,
        smoothing_sigma_m=sigma_m,
        levels=levels,
        levels_source=source,
        results=results,
        islands_removed=islands,
        verdict=verdict,
        scale=level_scale(levels, UNIT, ramp_index),
    )


def nuclide_geojson(nmap: NuclideMap, source_crs: str) -> dict[str, Any]:
    """FeatureCollection in WGS 84: one MultiPolygon feature per reached level (property ``level_cps``).

    The collection carries the shared properties, all levels and the levels not reached as the foreign member
    ``metadata``, so a nuclide without any contour still documents its verdict and threshold.
    """
    transformer = to_lonlat_transformer(source_crs)
    common = nmap.properties()
    features = []
    for result in nmap.results:
        coordinates = [c for p in result.polygons if (c := polygon_to_lonlat(p, transformer)) is not None]
        if not coordinates:
            continue
        level = result.level_usv_h  # LevelResult is shared with the dose isolines; the value is in cps here
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "level_cps": level,
                    "level_sigma": _round(level / nmap.noise_cps, 2) if nmap.noise_cps > 0 else None,
                    "area_m2": round(result.area_m2, 1),
                    "polygons": len(coordinates),
                    **common,
                },
                "geometry": {"type": "MultiPolygon", "coordinates": coordinates},
            }
        )
    reached = {f["properties"]["level_cps"] for f in features}
    metadata = {
        **common,
        "levels_cps": nmap.levels,
        "levels_not_reached": [lv for lv in nmap.levels if lv not in reached],
        "max_excess_cps": _round(nmap.max_excess_cps, 4),
        "noise_islands_removed": nmap.islands_removed,
    }
    return feature_collection(features, name=f"{nmap.name}_cps", metadata=metadata)


def _verdict_text(nmap: NuclideMap) -> str:
    v = nmap.verdict
    state = "present" if v.present else "absent"
    how = "config" if v.method == "config" else "auto"
    score = f", score {v.score:.1f}" if v.score is not None else ""
    return f"{state} ({how}{score})"


def plot_nuclide_maps(path: Path, grid: SurveyGrid, maps: list[NuclideMap]) -> None:
    """Combined figure: one panel per nuclide with its level classes, contour outlines and peak marker."""
    from matplotlib.cm import ScalarMappable
    from matplotlib.figure import Figure

    from .overview import grid_extent, save_figure

    west, east, south, north = grid_extent(grid)
    x0, y0 = float(grid.easting[0]), float(grid.northing[0])
    extent = (west - x0, east - x0, south - y0, north - y0)
    ncols = min(2, max(len(maps), 1))
    nrows = max(math.ceil(len(maps) / ncols), 1)
    fig = Figure(figsize=(max(6.2 * ncols, 7.2), 5.4 * nrows + 0.4), layout="constrained")
    axes = fig.subplots(nrows, ncols, squeeze=False).ravel()
    for ax in axes[len(maps) :]:
        ax.set_axis_off()
    for ax, nmap in zip(axes, maps, strict=False):
        ax.set_facecolor("#f2f2f2")
        ax.imshow(np.isfinite(nmap.raw_cps), origin="lower", extent=extent, cmap="Greys", vmin=0, vmax=8, zorder=0)
        if nmap.levels and nmap.levels[0] > 0:  # sub-threshold structure in grey, so an empty map still shows its noise
            ax.imshow(
                np.where(nmap.contoured_cps < nmap.levels[0], nmap.excess_cps, np.nan),
                origin="lower",
                extent=extent,
                cmap="Greys",
                vmin=-nmap.levels[0],
                vmax=nmap.levels[0],
                alpha=0.6,
                zorder=0.5,
            )
        ax.imshow(nmap.scale.rgba(nmap.contoured_cps), origin="lower", extent=extent, zorder=1)
        for result in nmap.results:
            for polygon in result.polygons:
                for ring in polygon:
                    ax.plot(ring[:, 0] - x0, ring[:, 1] - y0, color="black", linewidth=0.5, zorder=2)
        if nmap.levels_reached:
            row, col = np.unravel_index(int(np.nanargmax(nmap.contoured_cps)), nmap.contoured_cps.shape)
            ax.plot(grid.easting[col] - x0, grid.northing[row] - y0, "+", color="black", markersize=9, zorder=3)
        if nmap.levels:
            cmap, norm = nmap.scale.mpl()
            bar = fig.colorbar(ScalarMappable(norm=norm, cmap=cmap), ax=ax, shrink=0.85, pad=0.02)
            bar.set_ticks(np.arange(len(nmap.levels)) + 0.5, labels=[f"{lv:.4g}" for lv in nmap.levels])
            bar.set_label("net count rate above baseline [counts/s]")
        reached = "no level reached" if not nmap.levels_reached else f"{len(nmap.levels_reached)} level(s) reached"
        ax.set_title(
            f"{nmap.name}: {_verdict_text(nmap)}\n"
            f"baseline {nmap.baseline_cps:.3g} cps, noise {nmap.noise_cps:.2g} cps, "
            f"smoothing {nmap.smoothing_sigma_m:g} m; {reached}",
            fontsize=9,
        )
        ax.set_xlim(extent[0], extent[1])
        ax.set_ylim(extent[2], extent[3])
        ax.set_aspect("equal")
        ax.set_xlabel("east of the SW grid node [m]", fontsize=8)
        ax.set_ylabel("north of the SW grid node [m]", fontsize=8)
        ax.tick_params(labelsize=7)
    fig.suptitle(
        "Level 3: net count rate maps (smoothed, far-field baseline subtracted)\n"
        f"SW origin E = {x0:.2f}, N = {y0:.2f} m; grey = below lowest level, + = peak above threshold",
        fontsize=11 if ncols > 1 else 9,
    )
    save_figure(fig, path, 110)
