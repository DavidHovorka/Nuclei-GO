"""Level 1: dose rate isolines as filled polygons.

Each configured level becomes one GeoJSON feature whose MultiPolygon covers the area where H*(10) is at or above
that level. Values between grid nodes are linearly interpolated by the contouring algorithm. Optional Gaussian
smoothing (:mod:`hotspots.smoothing`) is applied first; it is off by default because it lowers hotspot peaks.

Missing grid nodes are NaN. They are masked for contourpy, which then contours only grid cells whose corners are
measured (with ``corner_mask`` also the measured triangle of a cell with one missing corner). Polygons therefore
end at the edge of the measured area and never extend into a gap or beyond the survey.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
from contourpy import FillType, contour_generator

from .geo import feature_collection, polygon_to_lonlat, signed_area, to_lonlat_transformer

if TYPE_CHECKING:
    from .dataset import SurveyGrid

MIN_RING_AREA_M2 = 1e-6  # drops degenerate rings around a single node that equals the level


@dataclass
class LevelResult:
    level_usv_h: float
    polygons: list[list[np.ndarray]]  # each polygon: outer ring, then holes, in projected metres
    nodes_at_or_above: int

    @property
    def reached(self) -> bool:
        """True when at least one grid node is at or above the level, even if its polygon area is negligible."""
        return self.nodes_at_or_above > 0

    @property
    def area_m2(self) -> float:
        return sum(abs(signed_area(p[0])) - sum(abs(signed_area(h)) for h in p[1:]) for p in self.polygons)


def filled_polygons(easting: np.ndarray, northing: np.ndarray, dose: np.ndarray, level: float) -> list:
    """Polygons covering ``dose >= level``. Regions touching the survey edge are closed along the edge.

    contourpy fills ``lower < z <= upper``, so the lower bound is moved just below the level to keep nodes that
    equal it exactly, such as a plateau at the level or a maximum equal to it.
    """
    finite = np.isfinite(dose)
    if not finite.any():
        return []
    top = float(np.max(dose[finite]))
    if top < level:
        return []
    lower = float(np.nextafter(level, -np.inf))
    z = dose if finite.all() else np.ma.masked_array(dose, mask=~finite)
    generator = contour_generator(x=easting, y=northing, z=z, fill_type=FillType.OuterOffset, corner_mask=True)
    points, offsets = generator.filled(lower, top)
    polygons = []
    for pts, offs in zip(points, offsets, strict=True):
        rings = [pts[offs[i] : offs[i + 1]] for i in range(len(offs) - 1)]
        kept = [r for r in rings if len(r) >= 4 and abs(signed_area(r)) > MIN_RING_AREA_M2]
        if kept and kept[0] is rings[0]:  # never promote a hole when the outer ring is degenerate
            polygons.append(kept)
    return polygons


def nodes_at_or_above(values: np.ndarray, level: float) -> int:
    """Number of finite measured nodes with a value at or above ``level``."""
    arr = np.asarray(values, dtype=float)
    return int(np.count_nonzero(np.isfinite(arr) & (arr >= level)))


def compute_isolines(
    easting: np.ndarray, northing: np.ndarray, dose: np.ndarray, levels: tuple[float, ...]
) -> list[LevelResult]:
    return [
        LevelResult(level, filled_polygons(easting, northing, dose, level), nodes_at_or_above(dose, level))
        for level in levels
    ]


def isolines_geojson(results: list[LevelResult], source_crs: str, properties: dict[str, Any]) -> dict[str, Any]:
    """GeoJSON FeatureCollection in WGS 84 with one feature per reached level (property ``level_uSv_h``)."""
    transformer = to_lonlat_transformer(source_crs)
    features = []
    for result in results:
        coordinates = [c for p in result.polygons if (c := polygon_to_lonlat(p, transformer)) is not None]
        if not coordinates:
            continue
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "level_uSv_h": result.level_usv_h,
                    "area_m2": round(result.area_m2, 1),
                    "polygons": len(coordinates),
                    **properties,
                },
                "geometry": {
                    "type": "MultiPolygon",
                    "coordinates": coordinates,
                },
            }
        )
    return feature_collection(features)


def plot_isolines(
    path: Path,
    grid: SurveyGrid,
    dose_usv_h: np.ndarray,
    results: list[LevelResult],
    crs: str,
    smoothing_sigma_m: float = 0.0,
) -> None:
    """Static Level 1 figure: H*(10) dose rate raster with filled-isoline outlines."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.lines import Line2D

    from .colors import DOSE_SCALE
    from .overview import grid_extent, save_figure, stepped_colorbar

    west, east, south, north = grid_extent(grid)
    x0, y0 = float(grid.easting[0]), float(grid.northing[0])
    extent = (west - x0, east - x0, south - y0, north - y0)

    fig = Figure(figsize=(8.0, 6.8), layout="constrained")
    FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    ax.set_facecolor("#f2f2f2")
    ax.imshow(DOSE_SCALE.rgba(dose_usv_h), origin="lower", extent=extent, zorder=1)

    reached = [r for r in results if r.reached]
    unreached = [r for r in results if not r.reached]
    plotted = [r for r in reached if r.polygons]
    n_plotted = len(plotted)
    legend_handles: list[Line2D] = []
    for idx, result in enumerate(plotted):
        lw = 0.8 + 1.2 * (idx / (n_plotted - 1)) if n_plotted > 1 else 1.2
        for polygon in result.polygons:
            for ring in polygon:
                xs = ring[:, 0] - x0
                ys = ring[:, 1] - y0
                ax.plot(xs, ys, color="white", linewidth=lw + 0.9, alpha=0.7, zorder=2)
                ax.plot(xs, ys, color="#111111", linewidth=lw, zorder=2.5)
        legend_handles.append(
            Line2D(
                [0],
                [0],
                color="#111111",
                linewidth=lw,
                label=f"≥ {result.level_usv_h:g} µSv/h ({result.area_m2:.0f} m²)",
            )
        )

    if legend_handles:
        ax.legend(
            handles=legend_handles,
            title="Isolines",
            title_fontsize=8,
            fontsize=8,
            loc="upper right",
            framealpha=0.88,
            edgecolor="#cccccc",
        )

    stepped_colorbar(fig, ax, DOSE_SCALE, "H*(10) dose rate [µSv/h]")

    finite = np.isfinite(dose_usv_h)
    max_text = f"max {float(np.max(dose_usv_h[finite])):.3g} µSv/h" if finite.any() else "no finite dose values"
    smooth_text = f"smoothed σ = {smoothing_sigma_m:g} m" if smoothing_sigma_m > 0 else "unsmoothed"
    level_parts: list[str] = []
    if reached:
        level_parts.append("reached: " + ", ".join(f"{r.level_usv_h:g}" for r in reached) + " µSv/h")
    else:
        level_parts.append("no levels reached")
    if unreached:
        level_parts.append(", ".join(f"{r.level_usv_h:g}" for r in unreached) + " µSv/h not reached")

    ax.set_title(
        f"Level 1: H*(10) dose rate isolines ({max_text}, {smooth_text})\n"
        f"{'; '.join(level_parts)}\n"
        f"SW origin ({crs}): E {x0:.2f} m, N {y0:.2f} m",
        fontsize=9.5,
    )
    ax.set_xlim(extent[0], extent[1])
    ax.set_ylim(extent[2], extent[3])
    ax.set_aspect("equal")
    ax.set_xlabel("east of the SW grid node [m]")
    ax.set_ylabel("north of the SW grid node [m]")
    ax.tick_params(labelsize=8)
    save_figure(fig, path, 120)
